"""元数据配置服务（API 层调用）。"""

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.clients.warehouse_client_manager import warehouse_client_manager
from app.core.exceptions import AppException
from app.repositories.es.value_es_repository import ValueESRepository
from app.repositories.warehouse.dw_repository import DWRepository
from app.repositories.mysql.meta_mysql_repository import MetaMySQLRepository
from app.repositories.mysql.metadata_config_mysql_repository import (
    MetadataConfigMySQLRepository,
)
from app.repositories.qdrant.column_qdrant_repository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository
from app.schemas.metadata import MetadataDraft
from app.services.meta_knowledge_service import MetaKnowledgeService


class MetadataConfigService:
    """元数据配置业务服务，负责解析、持久化与知识库同步。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = MetadataConfigMySQLRepository(session)

    @staticmethod
    def _draft_to_yaml(draft: MetadataDraft) -> str:
        """将可视化编辑草稿序列化为 YAML，并精确控制 Flow/Block 样式。"""

        class FlowList(list):
            """标记该列表使用流式布局 [a, b]。"""
            pass

        def mark_flow_lists(data):
            """递归遍历字典，将特定的 key（如 alias）的值标记为 FlowList。"""
            if isinstance(data, dict):
                new_dict = {}
                for k, v in data.items():
                    if k == "alias" and isinstance(v, list):
                        new_dict[k] = FlowList(v)
                    else:
                        new_dict[k] = mark_flow_lists(v)
                return new_dict
            elif isinstance(data, list):
                return [mark_flow_lists(item) for item in data]
            return data

        class CustomDumper(yaml.SafeDumper):
            def represent_flow_list(self, data):
                return self.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=True)

        CustomDumper.add_representer(FlowList, CustomDumper.represent_flow_list)

        # 1. 转换 Pydantic 模型为 dict
        payload = draft.model_dump(mode="json", exclude_none=True)
        # 2. 标记需要 Flow 样式的字段
        payload = mark_flow_lists(payload)

        # 3. 序列化
        return yaml.dump(
            payload,
            allow_unicode=True,
            sort_keys=False,
            Dumper=CustomDumper,
            width=1000,
            default_flow_style=False,  # 默认使用 Block 样式
        )

    @staticmethod
    def _yaml_to_draft(content: str) -> MetadataDraft:
        """将 YAML 文本解析为经过校验的草稿对象。"""
        try:
            raw_data = yaml.safe_load(content) or {}
        except yaml.YAMLError as exc:
            raise AppException(400, "INVALID_YAML", "元数据 YAML 解析失败", str(exc)) from exc
        return MetadataDraft.model_validate(raw_data)

    async def preview(self, draft: MetadataDraft) -> tuple[str, MetadataDraft]:
        """根据草稿生成 YAML 预览内容。"""
        yaml_content = self._draft_to_yaml(draft)
        return yaml_content, draft

    async def upload_preview(
        self, file_name: str, content: bytes
    ) -> tuple[str, MetadataDraft, str]:
        """解析上传的 YAML 文件并返回预览数据。"""
        text_content = content.decode("utf-8")
        draft = self._yaml_to_draft(text_content)
        return file_name, draft, text_content

    async def list_configs(self, page: int, page_size: int) -> tuple[list[dict], int]:
        """分页查询所有已保存的元数据配置。"""
        return await self.repository.list_configs(page=page, page_size=page_size)

    async def get_config(self, config_id: int) -> dict:
        """查询单个元数据配置。"""
        config = await self.repository.get_config(config_id=config_id)
        if config is None:
            raise AppException(404, "METADATA_CONFIG_NOT_FOUND", "元数据配置不存在")

        # 将 YAML 内容解析为 draft 对象，供前端可视化展示
        try:
            config["draft"] = self._yaml_to_draft(config["content"])
        except Exception:
            config["draft"] = None

        return config

    async def delete_config(self, config_id: int) -> None:
        """删除元数据配置。"""
        success = await self.repository.delete_config(config_id=config_id)
        if not success:
            raise AppException(404, "METADATA_CONFIG_NOT_FOUND", "元数据配置不存在")

    async def create_config(
        self,
        config_name: str,
        description: str | None,
        draft: MetadataDraft,
        created_by: str,
    ) -> dict:
        """保存一个经过校验的元数据草稿。"""
        content = self._draft_to_yaml(draft)
        return await self.repository.create_config(
            config_name=config_name,
            description=description,
            content=content,
            created_by=created_by,
        )

    async def update_config(
        self,
        config_id: int,
        config_name: str,
        description: str | None,
        draft: MetadataDraft,
        updated_by: str,
    ) -> dict:
        """更新已保存的元数据配置。"""
        # 1. 检查是否存在并校验 Draft 内容
        await self.get_config(config_id)
        content = self._draft_to_yaml(draft)
        # 2. 持久化更新
        return await self.repository.update_config(
            config_id=config_id,
            config_name=config_name,
            description=description,
            content=content,
            updated_by=updated_by,
        )

    async def update_config_from_yaml(
        self,
        config_id: int,
        config_name: str,
        description: str | None,
        content: str,
        updated_by: str,
    ) -> dict:
        """使用原始 YAML 更新元数据配置。"""
        # 1. 检查是否存在并校验 YAML 格式
        await self.get_config(config_id)
        self._yaml_to_draft(content)
        # 2. 持久化更新
        return await self.repository.update_config(
            config_id=config_id,
            config_name=config_name,
            description=description,
            content=content,
            updated_by=updated_by,
        )

    async def parse_saved_config(self, config_id: int) -> MetadataDraft:
        """读取并解析已保存配置的 YAML 内容。"""
        config = await self.get_config(config_id)
        return self._yaml_to_draft(config["content"])

    async def sync_to_knowledge_base(
        self,
        config_id: int,
        progress_callback: Callable[[int, str], Any] = None,
    ) -> None:
        """将保存的 YAML 配置构建为知识库数据。"""
        config = await self.get_config(config_id)

        # 重点：get_config 内部执行了 SELECT，在 SQLAlchemy 2.0 中会开启一个隐式事务。
        # 如果不 commit/rollback，后续 meta_service.build() 内部尝试开启新事务时会报 InvalidRequestError。
        # 既然是读操作，我们直接 commit 以关闭当前隐式事务。
        await self.session.commit()

        if (
            warehouse_client_manager.engine is None
            or qdrant_client_manager.client is None
            or embedding_client_manager.client is None
        ):
            # es 只承担取值全文召回，缺席时 ValueESRepository 会自行降级为空结果，
            # 因此不作为知识库同步的必需前置（local 模式可只起 mysql + qdrant）。
            raise AppException(503, "INFRA_NOT_READY", "知识库相关基础设施尚未就绪")

        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w", suffix=".yaml", encoding="utf-8", delete=False
            ) as temp_file:
                temp_file.write(config["content"])
                temp_path = Path(temp_file.name)

            meta_service = MetaKnowledgeService(
                meta_mysql_repository=MetaMySQLRepository(self.session),
                dw_repository=DWRepository(
                    warehouse_client_manager.engine, warehouse_client_manager.config
                ),
                column_qdrant_repository=ColumnQdrantRepository(qdrant_client_manager.client),
                embedding_client=embedding_client_manager.client,
                value_es_repository=ValueESRepository(es_client_manager.client),
                metric_qdrant_repository=MetricQdrantRepository(qdrant_client_manager.client),
            )
            await meta_service.build(temp_path, progress_callback=progress_callback)
        finally:
            if temp_path and temp_path.exists():
                os.unlink(temp_path)
