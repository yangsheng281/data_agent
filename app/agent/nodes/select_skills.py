from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.agent.utils.json_utils import parse_json_string_list
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt


async def select_skills(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    """由大模型决定调用哪些技能。"""
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "决策技能调用", "status": "running"})

    query = state["query"]
    skill_mysql_repository = runtime.context["skill_mysql_repository"]

    try:
        # 1. 从 MySQL 获取所有可用技能
        skills = await skill_mysql_repository.list_skills()
        if not skills:
            return {"available_skills": [], "selected_skill_ids": []}

        skill_list_str = "\n".join([
            f"- ID: {s.id}, 名称: {s.name}, 描述: {s.description}, 分类: {s.category or '通用'}, 标签: {', '.join(s.tags) if s.tags else '无'}" 
            for s in skills
        ])

        # 2. 调用 LLM 进行决策
        prompt = PromptTemplate(
            template=load_prompt("select_skills"),
            input_variables=["query", "skill_list"],
        )
        output_parser = StrOutputParser()
        chain = prompt | llm | output_parser

        result_text = await chain.ainvoke({"query": query, "skill_list": skill_list_str})
        selected_ids = parse_json_string_list(result_text)

        writer({"type": "progress", "step": "决策技能调用", "status": "success"})
        logger.info(f"大模型决策调用的技能 ID: {selected_ids}")
        
        return {
            "available_skills": list(skills),
            "selected_skill_ids": selected_ids
        }

    except Exception as e:
        logger.warning(f"决策技能调用失败: {str(e)}")
        writer({"type": "progress", "step": "决策技能调用", "status": "error"})
        return {"available_skills": [], "selected_skill_ids": []}
