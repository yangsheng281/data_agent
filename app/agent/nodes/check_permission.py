from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState, TableInfoState
from app.core.log import logger

_DENIED_MSG = (
    "抱歉，您目前没有权限访问与此问题相关的数据表，无法生成查询：\n"
    "{tables}\n"
    "请联系管理员为您开通所需数据表的访问权限后再试。"
)

_DENIED_COLUMN_MSG = (
    "抱歉，您查询涉及的以下字段已被管理员设置为不可访问，无法生成查询：\n"
    "{columns}\n"
    "请联系管理员开通相关字段权限后再试。"
)


async def check_permission(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    """权限检查节点（SQL 链路专用）。

    位于 merge_retrieved_info → check_permission，之后分叉：
    - 有权限 → filter_table → 正常 SQL 链路
    - 无权限 → END（本节点自行 emit 拒绝消息，不经过 answer_result）

    管理员直接放行；普通用户：
    - 按白名单过滤表（table_id 不在授权列表中的表整体移除）
    - 在已授权表内按黑名单过滤列（(table_id, col_name) 在屏蔽集合中的列移除）
    - 过滤后无任何可用表 → 权限拒绝，直接终止流程
    """
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "权限检查", "status": "running"})

    user_id = runtime.context["user_id"]
    permission_repo = runtime.context["permission_mysql_repository"]
    meta_repo = runtime.context["meta_mysql_repository"]

    try:
        summary = await permission_repo.get_user_permission_summary(user_id)

        # 管理员无限制，直接通过
        if summary is None or summary.is_admin:
            writer({"type": "progress", "step": "权限检查", "status": "success"})
            return {"permission_denied": False}

        table_infos: list[TableInfoState] = state.get("table_infos", [])

        # 构建表名 → 表 ID 映射（用于将召回结果中的表名反查 ID）
        all_tables = await meta_repo.list_all_tables()
        name_to_table_id = {t.name: t.id for t in all_tables}
        allowed_table_ids = set(summary.allowed_table_ids)

        # 构建被屏蔽列的 (table_id, col_name) 集合
        denied_pairs: set[tuple[str, str]] = set()
        for col_id in summary.denied_column_ids:
            col = await meta_repo.get_column_info_by_id(col_id)
            if col:
                denied_pairs.add((col.table_id, col.name))
            else:
                logger.warning(f"权限检查：denied_column_id={col_id} 在 column_info 中不存在，已跳过")

        logger.info(
            f"权限检查：denied_column_ids={summary.denied_column_ids}，"
            f"构建 denied_pairs={denied_pairs}"
        )

        # 按白名单过滤表，在授权表内按黑名单过滤列
        filtered: list[TableInfoState] = []
        all_removed_cols: list[str] = []  # 收集所有被屏蔽的必需字段，用于告知用户
        denied_tables: list[str] = []    # 收集无权访问的表名，用于告知用户
        for tbl in table_infos:
            table_id = name_to_table_id.get(tbl["name"])
            if table_id not in allowed_table_ids:
                logger.info(f"权限过滤：用户 {user_id} 无权访问表 '{tbl['name']}'")
                denied_tables.append(tbl["name"])
                continue
            before_cols = [c["name"] for c in tbl["columns"]]
            allowed_cols = [
                col for col in tbl["columns"]
                if (table_id, col["name"]) not in denied_pairs
            ]
            removed_cols = set(before_cols) - {c["name"] for c in allowed_cols}
            if removed_cols:
                logger.info(f"权限过滤：表 '{tbl['name']}' 屏蔽列 {removed_cols}")
                all_removed_cols.extend(f"{tbl['name']}.{c}" for c in removed_cols)
            else:
                logger.info(
                    f"权限过滤：表 '{tbl['name']}' 无列被屏蔽，"
                    f"table_id={table_id}，当前列={before_cols}"
                )
            filtered.append({**tbl, "columns": allowed_cols})

        logger.info(
            f"权限检查：用户 {user_id}，"
            f"原始 {len(table_infos)} 张表 → 授权后 {len(filtered)} 张表"
        )

        # 有必需字段被屏蔽：告知用户具体缺失的字段，直接终止，不生成 SQL
        if all_removed_cols:
            col_list = "\n".join(f"  · {c}" for c in all_removed_cols)
            msg = _DENIED_COLUMN_MSG.format(columns=col_list)
            logger.warning(f"用户 {user_id} 查询涉及屏蔽字段 {all_removed_cols}，权限拒绝")
            writer({"type": "progress", "step": "权限检查", "status": "success"})
            writer({"type": "assistant_delta", "data": msg})
            writer({"type": "assistant_end", "data": msg})
            return {
                "permission_denied": True,
                "table_infos": [],
                "answer": msg,
                "messages": [AIMessage(content=msg)],
            }

        if not filtered:
            # 整张表无权访问
            logger.warning(f"用户 {user_id} 无任何可用表，权限拒绝")
            table_list = "\n".join(f"  · {t}" for t in denied_tables) if denied_tables else "  · (未知表)"
            msg = _DENIED_MSG.format(tables=table_list)
            writer({"type": "progress", "step": "权限检查", "status": "success"})
            writer({"type": "assistant_delta", "data": msg})
            writer({"type": "assistant_end", "data": msg})
            return {
                "permission_denied": True,
                "table_infos": [],
                "answer": msg,
                "messages": [AIMessage(content=msg)],
            }

        writer({"type": "progress", "step": "权限检查", "status": "success"})
        return {"permission_denied": False, "table_infos": filtered}

    except Exception as e:
        writer({"type": "progress", "step": "权限检查", "status": "error"})
        logger.error(f"权限检查失败: {str(e)}")
        raise
