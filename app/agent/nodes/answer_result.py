import json

from langchain_core.messages import AIMessage
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt


def _chunk_text(content) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        texts: list[str] = []
        for item in content:
            if isinstance(item, str):
                texts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                texts.append(item.get("text", ""))
        return "".join(texts)

    return str(content) if content is not None else ""


async def answer_result(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "生成回复", "status": "running"})

    clarify_question = (state.get("clarify_question") or "").strip()
    if state.get("intent_type") in ("chat", "clarify") or clarify_question:
        answer = (clarify_question or state.get("direct_answer", "")).strip()
        writer({"type": "assistant_delta", "data": answer})
        writer({"type": "progress", "step": "生成回复", "status": "success"})
        writer({"type": "assistant_end", "data": answer})
        logger.info(f"直出回复（{state.get('intent_type') or 'chat'}）: {answer}")
        return {"answer": answer, "messages": [AIMessage(content=answer)]}

    query = state["query"]
    sql = state["sql"]
    sql_result = state["sql_result"]
    export_path = (state.get("export_path") or "").strip()
    export_error = (state.get("export_error") or "").strip()
    if export_path:
        export_note = f"已自动写入：{export_path}"
    elif export_error:
        export_note = f"自动写入失败：{export_error}"
    else:
        export_note = "无"

    try:
        prompt = PromptTemplate(
            template=load_prompt("answer_sql_result"),
            input_variables=["query", "sql", "sql_result", "row_count", "export_note"],
        )
        prompt_value = prompt.invoke(
            {
                "query": query,
                "sql": sql,
                "sql_result": json.dumps(sql_result, ensure_ascii=False),
                "row_count": len(sql_result),
                "export_note": export_note,
            }
        )

        answer_chunks: list[str] = []
        async for chunk in llm.astream(prompt_value):
            chunk_text = _chunk_text(chunk.content)
            if not chunk_text:
                continue
            answer_chunks.append(chunk_text)
            writer({"type": "assistant_delta", "data": chunk_text})

        answer = "".join(answer_chunks).strip()

        # 成功路径由模型在回复里说明（前端另有“已自动保存”行）；失败必须显式提示
        if export_error:
            suffix = f"\n\n自动写入失败：{export_error}"
            answer = f"{answer}{suffix}"
            writer({"type": "assistant_delta", "data": suffix})

        writer({"type": "progress", "step": "生成回复", "status": "success"})
        writer({"type": "assistant_end", "data": answer})
        logger.info(f"最终回复: {answer}")
        return {"answer": answer, "messages": [AIMessage(content=answer)]}
    except Exception as e:
        writer({"type": "progress", "step": "生成回复", "status": "error"})
        logger.error(f"生成回复失败: {str(e)}")
        raise
