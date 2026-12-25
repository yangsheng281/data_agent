"""按当前用户权限列出可查询的表。

反问与“列出我能查哪些表”两条链路都需要同一份清单，这里集中实现，
避免两处权限过滤逻辑走偏后泄露无权表。
"""

import re

from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.core.log import logger


# 反问文案里这些词属于口语/泛指，不算“编造表名”。
_GENERIC_TABLE_WORDS = {
    "数据表",
    "表名",
    "明细表",
    "全量表",
    "事实表",
    "维度表",
    "目标表",
    "源表",
    "临时表",
    "结果表",
    "哪张",
    "这张",
    "那张",
    "某张",
    "每张",
    "一张",
    "多张",
    "这些",
    "所有",
    "全部",
}
_TABLE_TOKEN_RE = re.compile(
    r"([A-Za-z0-9_\u4e00-\u9fff]{2,20})\s*表(?![A-Za-z0-9_\u4e00-\u9fff]|的)"
)
_GENERIC_TOKEN_SUFFIXES = ("哪张", "某张", "这张", "那张", "每张", "一张", "多张")


def sanitize_clarify_question(
    question: str, table_names: list[str], query: str
) -> str:
    """反问里出现元数据中不存在的表名时，换成真实清单，避免模型编造。

    模型常在没有表清单时举例“订单表/客户表/流水表”，这些表并不存在，
    会让用户误以为系统里有这些表。
    """
    if not table_names:
        return question
    known = {name.lower() for name in table_names}
    for match in _TABLE_TOKEN_RE.finditer(question or ""):
        token = match.group(1).strip()
        if token in _GENERIC_TABLE_WORDS or token.endswith(_GENERIC_TOKEN_SUFFIXES):
            continue
        lowered = token.lower()
        if lowered in known or any(lowered in name for name in known):
            continue
        preview = "、".join(table_names[:10])
        suffix = f" 等 {len(table_names)} 张" if len(table_names) > 10 else ""
        return (
            f"「{query}」还缺少要查询的表，我不能用元数据里没有的表去猜。"
            f"当前可查询的表有：{preview}{suffix}。"
            "请指明要查哪张表（或说明指标、关联字段），我再生成 SQL。"
        )
    return question


async def list_allowed_table_names(runtime: Runtime[DataAgentContext]) -> list[str]:
    """返回当前用户可见的表名（按字母序）；元数据不可用时返回空列表。"""
    try:
        permission_repo = runtime.context["permission_mysql_repository"]
        meta_repo = runtime.context["meta_mysql_repository"]
        user_id = runtime.context["user_id"]

        all_tables = await meta_repo.list_all_tables()
        summary = await permission_repo.get_user_permission_summary(user_id)
        if summary is not None and not summary.is_admin:
            allowed = set(summary.allowed_table_ids)
            all_tables = [table for table in all_tables if table.id in allowed]
        return sorted(table.name for table in all_tables)
    except Exception as e:  # noqa: BLE001 - 清单取不到时调用方走兜底文案
        logger.warning(f"读取可查询表清单失败，回退: {type(e).__name__}: {e}")
        return []
