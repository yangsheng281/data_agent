import re

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.agent.utils.json_utils import parse_json_object
from app.agent.utils.table_listing import list_allowed_table_names, sanitize_clarify_question
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt


DEFAULT_CHAT_ANSWER = (
    "我是提数助手：你把提数需求写清楚（涉及的表、口径、关联字段、筛选条件、目标路径），"
    "我会生成 SQL 并执行，把结果写成 CSV 到指定路径；"
    "也支持上传样本 CSV 建表后按需求关联数仓表提取数据。"
    "需求不明确时我会先反问确认。"
)

# “列出/查看我有哪些表”是元数据问题，不该走 SQL 生成（模型会写 SHOW TABLES
# 或凭空列举），这里按权限直接从元数据库回答，结果确定且不会泄露无权表。
_LIST_TABLES_PATTERNS = (
    r"(列出|显示|查看|给出|告诉我).{0,12}(数据表|表)(清单|列表)?[？?。!！]*$",
    r"(我)?(有|拥有|可以|可|能).{0,6}(哪些|什么|多少).{0,4}(数据表|表)",
    r"(所有|全部|可用|可查询|有权限).{0,6}(数据表|表)[？?。!！]*$",
)

# 只说了“要查”但没说“查什么”的整句，直接反问，不必调模型。
_VAGUE_QUERY_PATTERN = re.compile(
    r"^(帮我|请|麻烦|帮忙)?\s*(查|查询|统计|看|看一下|分析|导出|提数|取数)"
    r"(一下|下)?(数据|数|结果|情况)?[。？?！!]*$"
)

# 出现这些词说明查询对象已经足够具体，即使模型判了 clarify 也强制走 SQL 流程。
_STRONG_SQL_HINTS = (
    "多少", "几个", "几条", "几笔", "总数", "合计", "求和", "平均",
    "占比", "排名", "列出", "导出", "分组", "同比", "环比",
)

DEFAULT_CLARIFY_QUESTION = (
    "这个问题还需要补充一点信息我才能生成 SQL：你想看哪张表、哪个指标，"
    "以及时间范围或筛选条件是什么？例如：统计某张表在最近一个月按 cell 的记录数。"
)

def _is_list_tables_query(query: str) -> bool:
    normalized = query.strip()
    return any(re.search(pattern, normalized) for pattern in _LIST_TABLES_PATTERNS)


def _is_vague_query(query: str) -> bool:
    return bool(_VAGUE_QUERY_PATTERN.match(query.strip()))


def _has_strong_sql_hint(query: str) -> bool:
    return any(hint in query for hint in _STRONG_SQL_HINTS)


async def _answer_table_list(runtime: Runtime[DataAgentContext]) -> str | None:
    """按当前用户的权限返回可查询表清单；取不到元数据时返回 None 走原流程。"""
    names = await list_allowed_table_names(runtime)
    if not names:
        return None
    listing = "、".join(names)
    return f"你当前可查询的表共 {len(names)} 张：{listing}。"


async def route_intent(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "识别意图", "status": "running"})

    query = state["query"].strip()

    if _is_list_tables_query(query):
        answer = await _answer_table_list(runtime)
        if answer:
            writer({"type": "progress", "step": "识别意图", "status": "success"})
            logger.info(f"识别为表清单问题，按权限直接回答: {query}")
            return {"intent_type": "chat", "direct_answer": answer}

    if _is_vague_query(query):
        writer({"type": "progress", "step": "识别意图", "status": "success"})
        logger.info(f"识别为空泛请求，直接反问: {query}")
        return {
            "intent_type": "clarify",
            "clarify_question": DEFAULT_CLARIFY_QUESTION,
            "direct_answer": DEFAULT_CLARIFY_QUESTION,
        }

    table_names = await list_allowed_table_names(runtime)
    try:
        prompt = PromptTemplate(
            template=load_prompt("classify_query_intent"),
            input_variables=["query", "tables"],
        )
        output_parser = StrOutputParser()
        chain = prompt | llm | output_parser

        result = parse_json_object(
            await chain.ainvoke(
                {
                    "query": query,
                    "tables": "、".join(table_names) or "（当前账号没有可查询的表）",
                }
            )
        )
        intent_type = str(result.get("intent_type", "sql")).strip().lower()
        direct_answer = str(result.get("direct_answer", "")).strip()
        clarify_question = str(result.get("clarify_question", "")).strip() or direct_answer

        if intent_type == "chat":
            if not direct_answer:
                direct_answer = DEFAULT_CHAT_ANSWER
            writer({"type": "progress", "step": "识别意图", "status": "success"})
            logger.info(f"识别为闲聊问题，直接回复: {query}")
            return {"intent_type": "chat", "direct_answer": direct_answer}

        if intent_type == "clarify" and not _has_strong_sql_hint(query):
            question = sanitize_clarify_question(
                clarify_question or DEFAULT_CLARIFY_QUESTION, table_names, query
            )
            writer({"type": "progress", "step": "识别意图", "status": "success"})
            logger.info(f"识别为信息不足，反问补充: {query} -> {question}")
            return {
                "intent_type": "clarify",
                "clarify_question": question,
                "direct_answer": question,
            }

        writer({"type": "progress", "step": "识别意图", "status": "success"})
        return {"intent_type": "sql", "direct_answer": ""}
    except Exception as e:
        logger.warning(f"识别意图失败，回退到 SQL 流程: {str(e)}")

    writer({"type": "progress", "step": "识别意图", "status": "success"})
    return {"intent_type": "sql", "direct_answer": ""}
