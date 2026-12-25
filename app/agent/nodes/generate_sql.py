import yaml
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.agent.utils.text_utils import sanitize_sql_text
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt


async def generate_sql(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "生成SQL", "status": "running"})

    query = state["query"]
    table_infos = state["table_infos"]
    metric_infos = state["metric_infos"]
    date_info = state["date_info"]
    db_info = state["db_info"]
    skill_knowledges = state.get("retrieved_skill_knowledges", [])
    previous_sql = (state.get("previous_sql") or "").strip()

    query_for_prompt = query
    continuation_cues = (
        "在此基础上",
        "上面的结果",
        "该结果",
        "这个结果",
        "上一步",
        "接着",
        "匹配记录",
        "已上传样本",
    )
    if previous_sql and any(cue in query for cue in continuation_cues):
        # 上一轮结果存在且本轮是接着加工时，显式提醒模型用 CTE 复用，
        # 避免把“拿上面的结果再关联”重新做成原始表全量 JOIN。
        query_for_prompt = (
            f"{query}\n\n【系统提示】本轮是在上一轮结果的基础上继续加工，"
            "请用 `WITH prev AS (<上一轮SQL>)` 复用上一轮结果，不要重新从原始表全量计算。"
        )

    try:
        prompt = PromptTemplate(template=load_prompt("generate_sql"),
                                input_variables=["query", "table_infos", "metric_infos", "date_info", "db_info", "skill_knowledges", "previous_sql"])
        output_parser = StrOutputParser()

        chain = prompt | llm | output_parser

        result = await chain.ainvoke(
            {"query": query_for_prompt,
             "table_infos": yaml.dump(table_infos, allow_unicode=True, sort_keys=False),
             "metric_infos": yaml.dump(metric_infos, allow_unicode=True, sort_keys=False),
             "date_info": yaml.dump(date_info, allow_unicode=True, sort_keys=False),
             "db_info": yaml.dump(db_info, allow_unicode=True, sort_keys=False),
             "skill_knowledges": "\n".join([f"- {k.content}" for k in skill_knowledges]),
             "previous_sql": previous_sql or "无"
             })
        result = sanitize_sql_text(result)

        writer({"type": "progress", "step": "生成SQL", "status": "success"})
        logger.info(f"生成的SQL: {result}")
        return {"sql": result, "retry_count": 0}
    except Exception as e:
        writer({"type": "progress", "step": "生成SQL", "status": "error"})
        logger.error(f"生成SQL失败: {str(e)}")
        raise
