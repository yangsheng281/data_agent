from langgraph.constants import START, END
from langgraph.graph import StateGraph

from app.agent.context import DataAgentContext
from app.agent.nodes.add_extra_context import add_extra_context
from app.agent.nodes.answer_result import answer_result
from app.agent.nodes.auto_export import auto_export
from app.agent.nodes.check_clarity import check_clarity
from app.agent.nodes.check_permission import check_permission
from app.agent.nodes.correct_sql import correct_sql
from app.agent.nodes.execute_sql import execute_sql
from app.agent.nodes.extract_keywords import extract_keywords
from app.agent.nodes.filter_metric import filter_metric
from app.agent.nodes.filter_table import filter_table
from app.agent.nodes.generate_sql import generate_sql
from app.agent.nodes.merge_retrieved_info import merge_retrieved_info
from app.agent.nodes.prepare_query import prepare_query
from app.agent.nodes.recall_column import recall_column
from app.agent.nodes.recall_metric import recall_metric
from app.agent.nodes.recall_skill import recall_skill
from app.agent.nodes.recall_value import recall_value
from app.agent.nodes.route_intent import route_intent
from app.agent.nodes.select_skills import select_skills
from app.agent.nodes.validate_sql import validate_sql
from app.agent.state import DataAgentState


def build_graph(checkpointer=None):
    graph_builder = StateGraph(state_schema=DataAgentState, context_schema=DataAgentContext)

    # 节点注册
    graph_builder.add_node("prepare_query", prepare_query)
    graph_builder.add_node("route_intent", route_intent)
    graph_builder.add_node("extract_keywords", extract_keywords)
    graph_builder.add_node("select_skills", select_skills)
    graph_builder.add_node("recall_skill", recall_skill)
    graph_builder.add_node("recall_metric", recall_metric)
    graph_builder.add_node("recall_column", recall_column)
    graph_builder.add_node("recall_value", recall_value)
    graph_builder.add_node("merge_retrieved_info", merge_retrieved_info)
    graph_builder.add_node("check_permission", check_permission)
    graph_builder.add_node("filter_table", filter_table)
    graph_builder.add_node("filter_metric", filter_metric)
    graph_builder.add_node("check_clarity", check_clarity)
    graph_builder.add_node("add_extra_context", add_extra_context)
    graph_builder.add_node("generate_sql", generate_sql)
    graph_builder.add_node("validate_sql", validate_sql)
    graph_builder.add_node("correct_sql", correct_sql)
    graph_builder.add_node("execute_sql", execute_sql)
    graph_builder.add_node("auto_export", auto_export)
    graph_builder.add_node("answer_result", answer_result)

    # 边：主干链路
    graph_builder.add_edge(START, "prepare_query")
    graph_builder.add_edge("prepare_query", "route_intent")
    graph_builder.add_conditional_edges(
        "route_intent",
        lambda state: (
            "answer_result"
            if state.get("intent_type") in ("chat", "clarify")
            else "extract_keywords"
        ),
        {"answer_result": "answer_result", "extract_keywords": "extract_keywords"},
    )
    graph_builder.add_edge("extract_keywords", "select_skills")
    graph_builder.add_edge("select_skills", "recall_skill")
    graph_builder.add_edge("recall_skill", "recall_metric")
    graph_builder.add_edge("recall_metric", "recall_column")
    graph_builder.add_edge("recall_column", "recall_value")
    graph_builder.add_edge("recall_value", "merge_retrieved_info")
    graph_builder.add_edge("merge_retrieved_info", "filter_table")
    graph_builder.add_edge("filter_table", "filter_metric")
    # 召回后没有可用表/字段时先反问，避免模型凭空编造 SQL
    graph_builder.add_edge("filter_metric", "check_clarity")
    graph_builder.add_conditional_edges(
        "check_clarity",
        lambda state: "answer_result" if state.get("clarify_question") else "add_extra_context",
        {"answer_result": "answer_result", "add_extra_context": "add_extra_context"},
    )
    graph_builder.add_edge("add_extra_context", "check_permission")

    # 权限拒绝 → END（check_permission 已自行 emit 拒绝消息）；通过 → 生成 SQL
    graph_builder.add_conditional_edges(
        "check_permission",
        lambda state: END if state.get("permission_denied") else "generate_sql",
        {END: END, "generate_sql": "generate_sql"},
    )
    graph_builder.add_edge("generate_sql", "validate_sql")
    graph_builder.add_conditional_edges(
        "validate_sql",
        lambda state: "execute_sql" if state.get("error") is None else "correct_sql",
        {"execute_sql": "execute_sql", "correct_sql": "correct_sql"},
    )
    graph_builder.add_conditional_edges(
        "correct_sql",
        lambda state: "validate_sql" if state["retry_count"] <= state["max_retries"] else END,
        {"validate_sql": "validate_sql", END: END},
    )
    graph_builder.add_edge("execute_sql", "auto_export")
    graph_builder.add_edge("auto_export", "answer_result")
    graph_builder.add_edge("answer_result", END)

    if checkpointer is None:
        return graph_builder.compile()
    return graph_builder.compile(checkpointer=checkpointer)


graph = build_graph()
