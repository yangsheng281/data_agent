from collections.abc import Iterable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.entities.column_info import ColumnInfo
from app.entities.column_metric import ColumnMetric
from app.entities.metric_info import MetricInfo
from app.entities.table_info import TableInfo
from app.models.column_info_mysql import ColumnInfoMySQL
from app.models.table_info_mysql import TableInfoMySQL
from app.repositories.mysql.mappers.column_info_mapper import ColumnInfoMapper
from app.repositories.mysql.mappers.column_metric_mapper import ColumnMetricMapper
from app.repositories.mysql.mappers.metric_info_mapper import MetricInfoMapper
from app.repositories.mysql.mappers.table_info_mapper import TableInfoMapper


class MetaMySQLRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _merge_models(self, models: Iterable[object]) -> None:
        """按主键进行新增或更新，避免重复导入时报唯一键冲突。"""
        for model in models:
            await self.session.merge(model)

    async def save_table_infos(self, table_infos: list[TableInfo]):
        """批量保存表元信息。

        Args:
            table_infos: 表信息实体列表。
        """
        models = [TableInfoMapper.to_model(table_info) for table_info in table_infos]
        await self._merge_models(models)

    async def save_column_infos(self, columns_info: list[ColumnInfo]):
        """批量保存列元信息。

        Args:
            columns_info: 列信息实体列表。
        """
        models = [ColumnInfoMapper.to_model(column_info) for column_info in columns_info]
        await self._merge_models(models)

    async def save_metric_infos(self, metric_infos: list[MetricInfo]):
        """批量保存指标元信息。

        Args:
            metric_infos: 指标信息实体列表。
        """
        await self._merge_models(
            [MetricInfoMapper.to_model(metric_info) for metric_info in metric_infos]
        )

    async def save_column_metrics(self, column_metrics: list[ColumnMetric]):
        """批量保存列-指标映射关系。

        Args:
            column_metrics: 列-指标映射实体列表。
        """
        await self._merge_models(
            [ColumnMetricMapper.to_model(column_metric) for column_metric in column_metrics]
        )

    async def get_column_info_by_id(self, column_id: str) -> ColumnInfo | None:
        """根据列编号查询列元信息。

        Args:
            column_id: 列编号。

        Returns:
            列信息实体，未找到时返回 None。
        """
        result: ColumnInfoMySQL | None = await self.session.get(ColumnInfoMySQL, column_id)
        if result:
            return ColumnInfoMapper.to_entity(result)
        return None

    async def get_table_info_by_id(self, table_id: str) -> TableInfo | None:
        """根据表编号查询表元信息。

        Args:
            table_id: 表编号。

        Returns:
            表信息实体，未找到时返回 None。
        """
        result: TableInfoMySQL | None = await self.session.get(TableInfoMySQL, table_id)
        if result:
            return TableInfoMapper.to_entity(result)
        return None

    async def list_all_tables(self) -> list[TableInfo]:
        """查询所有表元信息。"""
        result = await self.session.execute(text("SELECT * FROM table_info ORDER BY name"))
        return [TableInfo(**row) for row in result.mappings().fetchall()]

    async def list_columns_by_table_id(self, table_id: str) -> list[ColumnInfo]:
        """查询指定表下的所有列元信息。"""
        result = await self.session.execute(
            text("SELECT * FROM column_info WHERE table_id = :table_id ORDER BY name"),
            {"table_id": table_id},
        )
        return [ColumnInfo(**row) for row in result.mappings().fetchall()]

    async def list_all_columns(self) -> list[ColumnInfo]:
        """查询所有列元信息（上传样本匹配用，一次取全量）。"""
        result = await self.session.execute(
            text("SELECT * FROM column_info ORDER BY table_id, name")
        )
        return [ColumnInfo(**row) for row in result.mappings().fetchall()]

    async def get_key_columns_by_table_id(self, table_id: str) -> list[ColumnInfo]:
        """查询指定表中所有主键和外键列。

        Args:
            table_id: 表编号。

        Returns:
            主键/外键列信息列表。
        """
        sql = """
              select *
              from column_info
              where table_id = :table_id
                and role in ('primary_key', 'foreign_key')
              """
        result = await self.session.execute(text(sql), {"table_id": table_id})
        return [ColumnInfo(**row) for row in result.mappings().fetchall()]
