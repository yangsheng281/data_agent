from typing import Any, TypedDict

from langgraph.graph import MessagesState

from app.entities.column_info import ColumnInfo
from app.entities.metric_info import MetricInfo
from app.entities.value_info import ValueInfo
from app.entities.skill import SkillKnowledge, Skill


class ColumnInfoState(TypedDict):
    name: str
    type: str
    role: str
    examples: list
    description: str
    alias: list[str]


class TableInfoState(TypedDict):
    name: str
    role: str
    description: str
    columns: list[ColumnInfoState]


class MetricInfoState(TypedDict):
    name: str
    description: str
    relevant_columns: list[str]
    alias: list[str]
    sql_examples: list[str]


class DateInfoState(TypedDict):
    date: str
    weekday: str
    quarter: str


class DBInfoState(TypedDict):
    database: str
    version: str


class DataAgentState(MessagesState, total=False):
    intent_type: str  # 当前输入意图，sql 表示走 Text2SQL，chat 表示直接回复，clarify 表示反问补充信息
    direct_answer: str  # 对于闲聊类问题，直接返回的固定回复
    clarify_question: str  # 关键信息缺失时的反问文本；非空即不生成 SQL，直接反问

    query: str  # 用户查询
    previous_sql: str  # 上一轮生成的 SQL（用户说“上面的结果”时作为 CTE 复用）
    keywords: list[str]  # 用户查询的关键字

    retrieved_columns: list[ColumnInfo]  # 召回的字段信息
    retrieved_values: list[ValueInfo]  # 召回的值信息
    retrieved_metrics: list[MetricInfo]  # 召回的指标信息
    retrieved_skill_knowledges: list[SkillKnowledge]  # 召回的技能知识信息
    
    available_skills: list[Skill]  # 可用的技能列表
    selected_skill_ids: list[str]  # 被选中的技能ID

    table_infos: list[TableInfoState]  # 表信息
    metric_infos: list[MetricInfoState]  # 指标信息

    date_info: DateInfoState  # 日期信息
    db_info: DBInfoState  # 数据库信息

    sql: str  # 生成的SQL
    sql_result: list[dict[str, Any]]  # SQL执行结果
    answer: str  # 大模型最终回复

    export_path: str  # 按用户指定路径自动落盘后的真实文件路径
    export_error: str  # 自动落盘失败原因（不阻断查询）
    export_target_hint: str  # 前端“提数路径”输入框传入的目标路径

    permission_denied: bool  # 权限检查未通过标记

    error: str | None  # 验证SQL时的错误信息

    retry_count: int  # 当前已纠错次数
    max_retries: int  # 最大允许纠错次数
