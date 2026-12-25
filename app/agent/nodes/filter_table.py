import yaml
import re

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.utils.json_utils import parse_json_object
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt

# “保留全部字段 / 全量留存 / 不去重”这类需求要求列不被裁剪，
# 交给 LLM 过滤只会丢掉字段，直接跳过本节点。
_KEEP_ALL_COLUMNS_PATTERN = re.compile(
    r"(全部字段|所有字段|保留.{0,12}字段|全量|不去重|所有列|全部列)"
)


async def filter_table(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "过滤表格", "status": "running"})

    query = state["query"]
    table_infos = state["table_infos"]

    if _KEEP_ALL_COLUMNS_PATTERN.search(query or ""):
        writer({"type": "progress", "step": "过滤表格", "status": "success"})
        logger.info("查询要求保留全部字段，跳过表/列裁剪: %s", [t["name"] for t in table_infos])
        return {"table_infos": table_infos}

    try:
        # 用LLM过滤表信息
        prompt = PromptTemplate(template=load_prompt("filter_table_info"), input_variables=["query", "table_infos"])
        output_parser = StrOutputParser()

        chain = prompt | llm | output_parser

        result = parse_json_object(
            await chain.ainvoke(
                {"query": query, "table_infos": yaml.dump(table_infos, allow_unicode=True, sort_keys=False)}
            )
        )

        for table_info in table_infos[:]:
            if table_info["name"] not in result:
                table_infos.remove(table_info)
            else:
                selected_columns = result[table_info["name"]]
                for column_info in table_info["columns"][:]:
                    if column_info["name"] not in selected_columns:
                        table_info["columns"].remove(column_info)

        writer({"type": "progress", "step": "过滤表格", "status": "success"})
        logger.info(f"过滤后的表信息: {[table_info['name'] for table_info in table_infos]}")
        return {"table_infos": table_infos}
    except Exception as e:
        writer({"type": "progress", "step": "过滤表格", "status": "error"})
        logger.error(f"过滤表失败:{str(e)}")
        raise
