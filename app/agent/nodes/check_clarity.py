"""生成 SQL 前的最后一道澄清检查。

两种情况改成反问，而不是让模型硬写：
1. 召回 + 裁剪之后一张可用的表/字段都没剩下；
2. 用户点名的英文表名（如 ``zzzz 表``）不在当前可查询的表清单里。

反问会顺带列出当前账号真正可查询的表，避免模型拿别的表顶替，
也避免用户反复试错。
"""

import re

from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState
from app.agent.utils.table_listing import list_allowed_table_names
from app.core.log import logger


# 只匹配“英文标识符 + 表”的写法（zzzz 表 / 表 zzzz）。中文口语“订单表”
# 不匹配，避免把业务别名误判成表名。
_TABLE_MENTION_RE = re.compile(r"(?:表\s*([A-Za-z0-9_]+)|([A-Za-z0-9_]+)\s*表)")

# “按 X 匹配”与“全量留存”同时出现时，INNER JOIN / LEFT JOIN 两种结果都说得通，
# 这类冲突交给模型自己拍板容易跑偏，先反问用户。
_JOIN_MATCH_RE = re.compile(r"(匹配|关联|join|拼接|合并|结合)", re.IGNORECASE)
_JOIN_KEEP_ALL_RE = re.compile(
    r"(全量|全部留存|全部保留|保留全部|不去重|无需去重|左连接|left\s*join)",
    re.IGNORECASE,
)
_JOIN_EXPLICIT_RE = re.compile(
    r"(内连接|inner\s*join|只保留匹配|仅保留匹配|只留下匹配|左连接|left\s*join)",
    re.IGNORECASE,
)

JOIN_CLARIFY_QUESTION = (
    "这段需求里的“按字段匹配”和“全量留存”会被理解成两种不同结果，我不确定你要哪种：\n"
    "① 内连接：只保留能匹配上的记录；\n"
    "② 左连接：主表全量保留，匹配不上的另一侧字段为空。\n"
    "请回复 1 或 2（也可以直接说“只保留匹配上的”或“全量保留”）。"
)


def _shared_columns(usable_tables: list[dict], threshold: int = 2) -> list[str]:
    """找出在多张被召回的表里同名的字段——这些才是可用的关联键。"""
    counter: dict[str, int] = {}
    for table in usable_tables:
        for column in table.get("columns") or []:
            name = str(column.get("name") or "").strip()
            if name:
                counter[name] = counter.get(name, 0) + 1
    return sorted(name for name, count in counter.items() if count >= threshold)


def _join_key_question(shared: list[str]) -> str:
    preview = "、".join(shared)
    return (
        f"要把这两张表关联起来，可用作关联字段的有：{preview}，但你没说要按哪个关联。\n"
        "请指定关联字段（可多选，例如“只用 cell”或“cell + user_date”），我再生成 SQL。"
    )


def _missing_named_table(query: str, table_names: list[str]) -> str | None:
    """查询里点名的英文表名不在可查询清单中时返回该名字。"""
    known = {name.lower() for name in table_names}
    for match in _TABLE_MENTION_RE.finditer(query):
        name = (match.group(1) or match.group(2) or "").strip("_")
        if len(name) < 3:
            continue
        lowered = name.lower()
        if lowered in known or any(lowered in known_name for known_name in known):
            continue
        return name
    return None


def _is_ambiguous_join(query: str, table_count: int) -> bool:
    """多表关联且同时出现“匹配 + 全量留存”时判定为需要澄清。"""
    if table_count < 2 or _JOIN_EXPLICIT_RE.search(query):
        return False
    return bool(_JOIN_MATCH_RE.search(query)) and bool(_JOIN_KEEP_ALL_RE.search(query))


def _build_question(query: str, table_names: list[str]) -> str:
    if table_names:
        preview = "、".join(table_names[:10])
        suffix = f" 等 {len(table_names)} 张" if len(table_names) > 10 else ""
        return (
            f"我在元数据里没有找到与「{query}」匹配的表或字段，暂时无法生成 SQL。"
            f"当前可查询的表有：{preview}{suffix}。"
            "请补充要查询的表名或指标名，或者换一种描述（例如：按 cell 统计 A69 命中数）。"
        )
    return (
        f"我在元数据里没有找到与「{query}」匹配的表或字段，当前账号也没有可查询的表，"
        "请联系管理员开通数据表权限后再试。"
    )


async def check_clarity(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "确认查询条件", "status": "running"})

    table_infos = state.get("table_infos") or []
    usable_tables = [table for table in table_infos if table.get("columns")]
    query = state.get("query", "")
    table_names = await list_allowed_table_names(runtime)
    missing_table = _missing_named_table(query, table_names)

    if usable_tables and missing_table is None:
        shared = _shared_columns(usable_tables)
        if (
            len(usable_tables) >= 2
            and len(shared) >= 2
            and _JOIN_MATCH_RE.search(query)
            and not any(name in query for name in shared)
        ):
            question = _join_key_question(shared)
            writer({"type": "progress", "step": "确认查询条件", "status": "success"})
            logger.info(f"关联字段不唯一且用户未指定，反问确认: {query} -> {shared}")
            return {
                "clarify_question": question,
                "direct_answer": question,
            }
        if _is_ambiguous_join(query, len(table_infos)):
            writer({"type": "progress", "step": "确认查询条件", "status": "success"})
            logger.info(f"连接方式存在歧义，反问确认: {query}")
            return {
                "clarify_question": JOIN_CLARIFY_QUESTION,
                "direct_answer": JOIN_CLARIFY_QUESTION,
            }
        writer({"type": "progress", "step": "确认查询条件", "status": "success"})
        return {"clarify_question": ""}

    if missing_table is not None:
        available = "、".join(table_names[:10]) if table_names else "（无）"
        question = (
            f"你说的表「{missing_table}」不在当前可查询的表清单里，我不能用其它表顶替。"
            f"当前可查询的表有：{available}。"
            "请确认表名，或告诉我你想看的指标，我再生成 SQL。"
        )
        logger.info(f"用户点名的表不存在，反问确认: {query} -> {missing_table}")
    else:
        question = _build_question(query, table_names)
        logger.info(f"召回结果为空，反问补充信息: {query}")

    writer({"type": "progress", "step": "确认查询条件", "status": "success"})
    return {
        "clarify_question": question,
        "direct_answer": question,
    }
