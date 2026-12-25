from langchain_core.messages import BaseMessage, HumanMessage, get_buffer_string
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.agent.utils.text_utils import sanitize_rewritten_query
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt


RECENT_HISTORY_MESSAGE_LIMIT = 10


def _get_message_text(message: BaseMessage) -> str:
    if isinstance(message.content, str):
        return message.content
    return str(message.content)


def _get_recent_history_messages(
        messages: list[BaseMessage], limit: int = RECENT_HISTORY_MESSAGE_LIMIT
) -> list[BaseMessage]:
    """返回当前问题之前的最近若干条历史消息。"""
    if limit <= 0:
        return []
    return messages[:-1][-limit:]


async def prepare_query(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "准备查询", "status": "running"})

    messages = state["messages"]
    latest_message = messages[-1]
    current_query = _get_message_text(latest_message)

    try:
        history_messages = _get_recent_history_messages(messages)
        if history_messages and isinstance(latest_message, HumanMessage):
            prompt = PromptTemplate(
                template=load_prompt("rewrite_follow_up_query"),
                input_variables=["history", "query"],
            )
            output_parser = StrOutputParser()
            chain = prompt | llm | output_parser

            rewritten_query = await chain.ainvoke(
                {
                    "history": get_buffer_string(history_messages),
                    "query": current_query,
                }
            )
            resolved_query = sanitize_rewritten_query(rewritten_query, current_query)
        else:
            resolved_query = current_query

        writer({"type": "progress", "step": "准备查询", "status": "success"})
        logger.info(
            f"当前轮解析后的查询: {resolved_query}; 使用最近历史消息条数: {len(history_messages)}"
        )
        return {
            "intent_type": "sql",
            "direct_answer": "",
            "query": resolved_query,
            "keywords": [],
            "retrieved_columns": [],
            "retrieved_values": [],
            "retrieved_metrics": [],
            "table_infos": [],
            "metric_infos": [],
            "sql": "",
            "sql_result": [],
            "answer": "",
            "error": None,
            "retry_count": 0,
            "max_retries": state.get("max_retries", 5),
        }
    except Exception as e:
        writer({"type": "progress", "step": "准备查询", "status": "error"})
        logger.error(f"准备查询失败: {str(e)}")
        raise
