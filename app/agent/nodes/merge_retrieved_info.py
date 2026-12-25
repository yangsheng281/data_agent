from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState, TableInfoState, MetricInfoState, ColumnInfoState
from app.core.log import logger
from app.entities.column_info import ColumnInfo
from app.entities.metric_info import MetricInfo
from app.entities.table_info import TableInfo
from app.entities.value_info import ValueInfo


async def merge_retrieved_info(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "合并召回信息", "status": "running"})

    retrieved_columns: list[ColumnInfo] = state["retrieved_columns"]
    retrieved_values: list[ValueInfo] = state["retrieved_values"]
    retrieved_metrics: list[MetricInfo] = state["retrieved_metrics"]

    meta_mysql_repository = runtime.context["meta_mysql_repository"]

    # key: column_id → ColumnInfo
    retrieved_columns_map: dict[str, ColumnInfo] = {c.id: c for c in retrieved_columns}

    table_infos: list[TableInfoState] = []

    try:
        # 补全指标关联字段
        for metric in retrieved_metrics:
            for col_id in metric.relevant_columns:
                if col_id not in retrieved_columns_map:
                    col = await meta_mysql_repository.get_column_info_by_id(col_id)
                    if col:
                        retrieved_columns_map[col_id] = col

        # 将召回值样本追加到对应字段的 examples
        for value in retrieved_values:
            col_id = value.column_id
            if col_id not in retrieved_columns_map:
                col = await meta_mysql_repository.get_column_info_by_id(col_id)
                if col:
                    retrieved_columns_map[col_id] = col
            if col_id in retrieved_columns_map:
                col = retrieved_columns_map[col_id]
                if value.value not in col.examples:
                    col.examples.append(value.value)

        # 按 table_id 分组
        table_to_columns_map: dict[str, list[ColumnInfo]] = {}
        for col in retrieved_columns_map.values():
            table_to_columns_map.setdefault(col.table_id, []).append(col)

        # 补全主外键（防止大模型找不到关联键）
        for table_id, cols in table_to_columns_map.items():
            existing_ids = {c.id for c in cols}
            key_cols = await meta_mysql_repository.get_key_columns_by_table_id(table_id)
            for kc in key_cols:
                if kc.id not in existing_ids:
                    cols.append(kc)

        # 构建 TableInfoState 列表
        for table_id, cols in table_to_columns_map.items():
            table: TableInfo = await meta_mysql_repository.get_table_info_by_id(table_id)
            if table is None:
                continue
            col_states = [
                ColumnInfoState(
                    name=c.name, type=c.type, role=c.role,
                    examples=c.examples, description=c.description, alias=c.alias,
                )
                for c in cols
            ]
            table_infos.append(
                TableInfoState(name=table.name, role=table.role,
                               description=table.description, columns=col_states)
            )

        # 构建 MetricInfoState 列表
        metric_infos: list[MetricInfoState] = [
            MetricInfoState(
                name=m.name, description=m.description,
                relevant_columns=m.relevant_columns, alias=m.alias,
                sql_examples=m.sql_examples,
            )
            for m in retrieved_metrics
        ]

        writer({"type": "progress", "step": "合并召回信息", "status": "success"})
        logger.info(
            f"合并召回信息: 表-{[t['name'] for t in table_infos]}, "
            f"指标-{[m['name'] for m in metric_infos]}"
        )
        return {"table_infos": table_infos, "metric_infos": metric_infos}
    except Exception as e:
        writer({"type": "progress", "step": "合并召回信息", "status": "error"})
        logger.error(f"合并召回信息失败: {str(e)}")
        raise
