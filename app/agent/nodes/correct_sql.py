import yaml
from langchain_core.messages import AIMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.agent.utils.text_utils import sanitize_sql_text
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt

_MAX_RETRY_MSG = (
    "抱歉，系统尝试多次修正 SQL 后仍未能生成有效查询，请稍后重试或换一种提问方式。\n"
    "最后一次错误信息：{error}"
)


async def correct_sql(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "校正SQL", "status": "running"})

    sql = state["sql"]
    error = state["error"]
    retry_count = state["retry_count"]
    max_retries = state["max_retries"]

    # 已达到最大重试次数，直接终止并告知用户
    if retry_count >= max_retries:
        msg = _MAX_RETRY_MSG.format(error=error)
        logger.warning(f"SQL 校正达到最大重试次数 {max_retries}，放弃。最后错误：{error}")
        writer({"type": "progress", "step": "校正SQL", "status": "error"})
        writer({"type": "assistant_delta", "data": msg})
        writer({"type": "assistant_end", "data": msg})
        return {
            "answer": msg,
            "messages": [AIMessage(content=msg)],
            "retry_count": max_retries + 1,
        }

    query = state["query"]
    table_infos = state["table_infos"]
    metric_infos = state["metric_infos"]
    date_info = state["date_info"]
    db_info = state["db_info"]

    try:
        prompt = PromptTemplate(template=load_prompt("correct_sql"), input_variables=["query", "metric_infos"])
        chain = prompt | llm | StrOutputParser()

        result = await chain.ainvoke(
            {"query": query,
             "table_infos": yaml.dump(table_infos, allow_unicode=True, sort_keys=False),
             "metric_infos": yaml.dump(metric_infos, allow_unicode=True, sort_keys=False),
             "date_info": yaml.dump(date_info, allow_unicode=True, sort_keys=False),
             "db_info": yaml.dump(db_info, allow_unicode=True, sort_keys=False),
             "sql": sql,
             "error": error
             })
        result = sanitize_sql_text(result)
        writer({"type": "progress", "step": "校正SQL", "status": "success"})
        logger.info(f"校正后的SQL: {result}")
        return {"sql": result, "retry_count": retry_count + 1}
    except Exception as e:
        writer({"type": "progress", "step": "校正SQL", "status": "error"})
        logger.error(f"校正SQL失败:{str(e)}")
        raise
