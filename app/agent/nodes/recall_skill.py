import asyncio
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState
from app.core.log import logger


async def recall_skill(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    """召回相关的技能知识 (RAG)。"""
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "召回技能知识", "status": "running"})

    query = state["query"]
    selected_skill_ids = state.get("selected_skill_ids", [])
    
    if not selected_skill_ids:
        return {"retrieved_skill_knowledges": []}

    embedding_client = runtime.context["embedding_client"]
    skill_knowledge_qdrant_repository = runtime.context["skill_knowledge_qdrant_repository"]

    try:
        # 1. 对查询进行向量化
        query_vector = await embedding_client.aembed_query(query)

        # 2. 并行在 Qdrant 中针对选中的 Skill 进行定向搜索
        tasks = [
            skill_knowledge_qdrant_repository.search(
                embedding=query_vector,
                skill_id=skill_id,
                score_threshold=0.4,
                limit=3
            ) for skill_id in selected_skill_ids
        ]
        
        results = await asyncio.gather(*tasks)
        
        # 合并结果并去重（根据 id）
        all_retrieved = []
        seen_ids = set()
        for knowledges in results:
            for k in knowledges:
                if k.id not in seen_ids:
                    all_retrieved.append(k)
                    seen_ids.add(k.id)

        writer({"type": "progress", "step": "召回技能知识", "status": "success"})
        logger.info(f"定向召回技能知识数量: {len(all_retrieved)}")
        
        return {
            "retrieved_skill_knowledges": all_retrieved
        }

    except Exception as e:
        writer({"type": "progress", "step": "召回技能知识", "status": "error"})
        logger.error(f"召回技能知识失败: {str(e)}")
        # 召回失败不中断主流程，返回空列表
        return {
            "retrieved_skill_knowledges": []
        }
