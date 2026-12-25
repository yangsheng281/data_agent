from dataclasses import dataclass
from typing import Any, AsyncIterator

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.checkpoint.redis import AsyncRedisSaver
from langgraph.checkpoint.memory import InMemorySaver

from app.agent.context import DataAgentContext
from app.agent.graph import build_graph
from app.conf.app_config import app_config
from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import mysql_client_manager
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.clients.redis_client_manager import redis_client_manager
from app.clients.warehouse_client_manager import warehouse_client_manager
from app.core.log import logger
from app.entities.conversation_turn import ConversationTurn
from app.repositories.es.value_es_repository import ValueESRepository
from app.repositories.warehouse.dw_repository import DWRepository
from app.repositories.mysql.conversation_history_mysql_repository import (
    ConversationHistoryMySQLRepository,
)
from app.repositories.mysql.meta_mysql_repository import MetaMySQLRepository
from app.repositories.mysql.permission_mysql_repository import PermissionMySQLRepository
from app.repositories.mysql.skill_mysql_repository import SkillMySQLRepository
from app.repositories.qdrant.column_qdrant_repository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository
from app.repositories.qdrant.skill_knowledge_qdrant_repository import SkillKnowledgeQdrantRepository


@dataclass(frozen=True)
class SessionIdentity:
    """会话身份标识。

    `user_id` 与 `thread_id` 共同确定一段对话的隔离范围：
    - `user_id` 用于区分不同用户。
    - `thread_id` 用于区分同一用户下的不同会话。
    """

    user_id: str
    thread_id: str

    def validate(self):
        """校验用户编号与会话编号是否同时存在。"""
        if not self.user_id or not self.thread_id:
            raise ValueError("user_id 和 thread_id 必须同时提供")

    def to_checkpoint_thread_id(self) -> str:
        """生成 LangGraph 检查点线程编号。

        LangGraph 的检查点以 thread 为粒度保存。这里将 `user_id` 和
        `thread_id` 组合成唯一键，避免不同用户复用同一 `thread_id`
        时发生会话串扰。
        """
        self.validate()
        return f"{self.user_id}::{self.thread_id}"

    def to_config(self) -> dict[str, dict[str, str]]:
        """生成 LangGraph 执行配置。"""
        self.validate()
        return {
            "configurable": {
                "thread_id": self.to_checkpoint_thread_id(),
            }
        }


class ConversationSessionService:
    """会话服务。

    该服务统一管理两类能力：
    - Redis checkpointer：保存 LangGraph 运行态短期记忆。
    - MySQL 历史仓储：保存可查询、可审计的会话历史记录。
    """

    def __init__(self):
        """初始化服务实例。"""
        self.checkpointer: AsyncRedisSaver | InMemorySaver | None = None
        self.checkpointer_cm = None
        self.graph = None

    async def init(self):
        """初始化会话执行依赖。

        该方法会完成以下动作：
        - 初始化 Text2SQL 所需的元数据库(ob)、数仓(ob)、Qdrant、Embedding、ES 客户端。
        - 初始化 Redis checkpointer，用于保存 LangGraph 短期记忆。
        - 编译带 checkpointer 的 graph。
        """
        mysql_client_manager.init()
        warehouse_client_manager.init()
        qdrant_client_manager.init()
        embedding_client_manager.init()
        # es/redis 是可降级依赖：local 模式只起 mysql 时不该阻断启动。
        # 取值全文索引（es）与短期记忆（redis）都有进程内兜底，缺一不可的只有
        # mysql/warehouse/qdrant/embedding。
        for manager, name in ((es_client_manager, "Elasticsearch"), (redis_client_manager, "Redis")):
            try:
                manager.init()
            except Exception as e:
                logger.warning(f"{name} 未配置或初始化失败（{type(e).__name__}: {e}），按缺席降级")

        self._assert_clients_ready()
        await self._check_qdrant_embedding_size()
        try:
            if redis_client_manager.client is None:
                raise RuntimeError("Redis 客户端缺席")
            self.checkpointer_cm = AsyncRedisSaver.from_conn_string(
                redis_client_manager.get_url()
            )
            self.checkpointer = await self.checkpointer_cm.__aenter__()
            # AsyncRedisSaver 依赖 RedisJSON + RediSearch，平台 redis 未装模块时会失败
            await self.checkpointer.asetup()
        except Exception as e:
            logger.warning(
                f"Redis 会话记忆不可用（{type(e).__name__}: {e}），"
                "降级为进程内记忆；进程重启后 LangGraph 短期记忆丢失"
            )
            if self.checkpointer_cm is not None:
                try:
                    await self.checkpointer_cm.__aexit__(None, None, None)
                except Exception:
                    pass
            self.checkpointer_cm = None
            self.checkpointer = InMemorySaver()
        self.graph = build_graph(checkpointer=self.checkpointer)
        logger.info("会话服务初始化完成")

    async def _check_qdrant_embedding_size(self) -> None:
        """核对平台 scope 集合的向量维度与配置是否一致。

        平台 qdrant 集合的维度由平台预置且项目无权重建，维度不一致时写入会被
        拒绝；这里提前告警，避免只在同步时报一句看不懂的 dimension 错误。
        """
        collection = app_config.qdrant.collection
        if not collection:
            return
        try:
            info = await qdrant_client_manager.client.get_collection(collection)
            size = getattr(info.config.params.vectors, "size", None)
        except Exception as e:
            logger.warning(f"读取 qdrant 集合 {collection} 维度失败：{type(e).__name__}: {e}")
            return
        if size and size != app_config.qdrant.embedding_size:
            logger.warning(
                f"qdrant 集合 {collection} 的向量维度为 {size}，"
                f"当前配置 EMBEDDING_DIMENSIONS={app_config.qdrant.embedding_size} 不一致，"
                "写入会被平台拒绝；请把 EMBEDDING_DIMENSIONS 调成集合维度"
            )

    async def close(self):
        """关闭服务并释放资源。"""
        if self.checkpointer is not None and self.checkpointer_cm is not None:
            await self.checkpointer_cm.__aexit__(None, None, None)
            self.checkpointer = None
            self.checkpointer_cm = None

        await mysql_client_manager.close()
        await warehouse_client_manager.close()
        await qdrant_client_manager.close()
        await es_client_manager.close()
        await redis_client_manager.close()

    def _assert_clients_ready(self):
        """检查所有基础设施客户端是否初始化完成。"""
        if mysql_client_manager.session_factory is None:
            raise RuntimeError("MySQL 会话工厂尚未初始化")
        if warehouse_client_manager.engine is None:
            raise RuntimeError("数仓客户端尚未初始化")
        if qdrant_client_manager.client is None:
            raise RuntimeError("Qdrant 客户端尚未初始化")
        if embedding_client_manager.client is None:
            raise RuntimeError("向量模型客户端尚未初始化")

    def _build_context(self, meta_repository: MetaMySQLRepository, user_id: str) -> DataAgentContext:
        """构造 Text2SQL 图运行时上下文。

        这里注入的是图执行所需的检索、元数据和数仓依赖。会话记忆本身
        不放在 `context` 中，而是由 LangGraph checkpointer 单独维护。
        """
        return DataAgentContext(
            user_id=user_id,
            embedding_client=embedding_client_manager.client,
            column_qdrant_repository=ColumnQdrantRepository(qdrant_client_manager.client),
            value_es_repository=ValueESRepository(es_client_manager.client),
            metric_qdrant_repository=MetricQdrantRepository(qdrant_client_manager.client),
            skill_knowledge_qdrant_repository=SkillKnowledgeQdrantRepository(qdrant_client_manager.client),
            meta_mysql_repository=meta_repository,
            skill_mysql_repository=SkillMySQLRepository(meta_repository.session),
            permission_mysql_repository=PermissionMySQLRepository(meta_repository.session),
            dw_repository=DWRepository(
                warehouse_client_manager.engine, warehouse_client_manager.config
            ),
        )

    @staticmethod
    def _message_text(message: BaseMessage) -> str:
        """提取 LangChain 消息对象中的文本内容。"""
        if isinstance(message.content, str):
            return message.content
        return str(message.content)

    async def chat(
            self,
            identity: SessionIdentity,
            user_message: str,
            export_path: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """流式执行一轮对话。

        执行流程如下：
        1. 使用 `identity` 定位 Redis 中的短期记忆。
        2. 通过 `graph.astream()` 持续产出执行过程事件。
        3. 图执行结束后，从最新检查点中提取最终状态。
        4. 将本轮输入、输出、解析后的查询、SQL 和结果写入 MySQL 历史表。
        5. 最后返回一个 `final` 事件，供前端拿到完整结果。
        """
        identity.validate()
        if self.graph is None:
            raise RuntimeError("会话服务尚未初始化")
        if self.checkpointer is None:
            raise RuntimeError("会话记忆存储尚未初始化")

        async with mysql_client_manager.session_factory() as session:
            meta_repository = MetaMySQLRepository(session)
            history_repository = ConversationHistoryMySQLRepository(session)

            previous_sql = ""
            try:
                turns = await history_repository.list_turns(
                    identity.user_id, identity.thread_id
                )
                for turn in reversed(turns[-3:]):
                    sql_text = (turn.generated_sql or "").strip()
                    if sql_text:
                        previous_sql = sql_text
                        break
            except Exception as e:  # noqa: BLE001 - 上一轮 SQL 取不到不影响本轮
                logger.warning(f"读取上一轮 SQL 失败: {type(e).__name__}: {e}")

            async for chunk in self.graph.astream(
                input={
                    "messages": [HumanMessage(content=user_message)],
                    "max_retries": 5,
                    # 用户说“上面的结果/在此基础上”时，生成 SQL 可直接复用上一轮 SQL
                    "previous_sql": previous_sql,
                    # 提数路径输入框的值：有值时 auto_export 直接写到该位置
                    "export_target_hint": export_path or "",
                },
                config=identity.to_config(),
                context=self._build_context(meta_repository, identity.user_id),
                stream_mode="custom",
            ):
                yield chunk

            checkpoint_tuple = await self.checkpointer.aget_tuple(identity.to_config())
            if checkpoint_tuple is None:
                raise RuntimeError("未找到会话执行后的检查点状态")

            result = dict(checkpoint_tuple.checkpoint.get("channel_values", {}))
            assistant_message = self._extract_last_ai_message(result["messages"])
            turn_number = await history_repository.append_turn(
                user_id=identity.user_id,
                thread_id=identity.thread_id,
                checkpoint_thread_id=identity.to_checkpoint_thread_id(),
                user_message=user_message,
                assistant_message=assistant_message,
                resolved_query=result["query"],
                generated_sql=result.get("sql"),
                sql_result=result.get("sql_result"),
            )
            logger.info(
                f"保存会话记录成功: user_id={identity.user_id}, thread_id={identity.thread_id}, turn={turn_number}"
            )
            # 反问轮次：state 里 clarify_question 非空即表示本轮没有生成 SQL，
            # 前端据此标注“需要补充信息”，不走结果卡片。
            need_clarification = bool((result.get("clarify_question") or "").strip())
            intent_type = "clarify" if need_clarification else (result.get("intent_type") or "sql")
            yield {
                "type": "final",
                "data": {
                    "turn_number": turn_number,
                    "query": result["query"],
                    "sql": result.get("sql"),
                    "sql_result": result.get("sql_result", []),
                    "answer": assistant_message,
                    "intent_type": intent_type,
                    "need_clarification": need_clarification,
                    "export_path": result.get("export_path") or "",
                },
            }

    async def get_history(self, identity: SessionIdentity) -> list[ConversationTurn]:
        """读取指定会话的轮次历史。"""
        identity.validate()

        async with mysql_client_manager.session_factory() as session:
            repository = ConversationHistoryMySQLRepository(session)
            return await repository.list_turns(identity.user_id, identity.thread_id)

    async def remember_turn(
        self, identity: SessionIdentity, user_message: str, assistant_message: str
    ) -> None:
        """把不经过图链路的轮次（样本提数、样本反问）写进会话短期记忆。

        样本提数是独立的 REST 接口，不会经过 LangGraph，因此不会自动写入
        checkpointer；若不补写，同一会话里切回普通 Text2SQL 时会“失忆”，
        改写节点拿不到上一轮在聊什么。
        """
        identity.validate()
        if self.graph is None or not assistant_message:
            return
        try:
            await self.graph.aupdate_state(
                identity.to_config(),
                {
                    "messages": [
                        HumanMessage(content=user_message),
                        AIMessage(content=assistant_message),
                    ]
                },
            )
            logger.info(
                f"样本提数轮次已写入会话记忆: thread_id={identity.thread_id}"
            )
        except Exception as e:  # noqa: BLE001 - 记忆写入失败不应影响本轮结果
            logger.warning(f"写入会话记忆失败: {type(e).__name__}: {e}")

    async def delete_history(self, identity: SessionIdentity):
        """删除指定会话的 MySQL 历史记录。

        该方法只删除持久化历史，不删除 Redis 中的短期记忆。如需彻底
        清空某个会话，应同时调用 `reset_thread_memory()`。
        """
        identity.validate()

        async with mysql_client_manager.session_factory() as session:
            repository = ConversationHistoryMySQLRepository(session)
            await repository.delete_session(identity.user_id, identity.thread_id)

    async def reset_thread_memory(self, identity: SessionIdentity):
        """清空指定会话在 Redis 中的短期记忆。"""
        identity.validate()
        if self.checkpointer is None:
            raise RuntimeError("会话服务尚未初始化")
        await self.checkpointer.adelete_thread(identity.to_checkpoint_thread_id())

    @classmethod
    def _extract_last_ai_message(cls, messages: list[BaseMessage]) -> str:
        """从消息列表中提取最后一条 AI 回复。"""
        for message in reversed(messages):
            if isinstance(message, AIMessage):
                return cls._message_text(message)
        raise RuntimeError("未找到模型回复消息")
