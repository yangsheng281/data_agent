import asyncio
import inspect
import json
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from langchain_openai import OpenAIEmbeddings
from omegaconf import OmegaConf

from app.conf.meta_config import MetaConfig
from app.core.log import logger
from app.entities.column_info import ColumnInfo
from app.entities.column_metric import ColumnMetric
from app.entities.metric_info import MetricInfo
from app.entities.table_info import TableInfo
from app.entities.value_info import ValueInfo
from app.repositories.es.value_es_repository import ValueESRepository
from app.repositories.mysql.meta_mysql_repository import MetaMySQLRepository
from app.repositories.qdrant.column_qdrant_repository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository
from app.repositories.warehouse.dw_repository import DWRepository


class MetaKnowledgeService:
    _QDRANT_ID_NAMESPACE = uuid.uuid5(
        uuid.NAMESPACE_DNS,
        f"{__module__}.{__qualname__}",
    )

    def __init__(
            self,
            meta_mysql_repository: MetaMySQLRepository,
            dw_repository: DWRepository,
            column_qdrant_repository: ColumnQdrantRepository,
            embedding_client: OpenAIEmbeddings,
            value_es_repository: ValueESRepository,
            metric_qdrant_repository: MetricQdrantRepository,
    ):
        """初始化元数据知识库构建服务。

        Args:
            meta_mysql_repository: 元数据库仓储。
            dw_repository: 数仓仓储（沙箱内由 ob 承载）。
            column_qdrant_repository: 字段向量仓储。
            embedding_client: 向量模型客户端。
            value_es_repository: 字段取值全文检索仓储。
            metric_qdrant_repository: 指标向量仓储。
        """
        self.meta_mysql_repository = meta_mysql_repository
        self.dw_repository = dw_repository
        self.column_qdrant_repository = column_qdrant_repository
        self.embedding_client = embedding_client
        self.value_es_repository = value_es_repository
        self.metric_qdrant_repository = metric_qdrant_repository

    async def _embed_texts(self, embedding_texts: list[str]) -> list[list[float]]:
        """按批次生成向量，避免单次请求过大。"""
        if not embedding_texts:
            return []

        embedding_batch_size = 10
        embeddings: list[list[float]] = []
        for i in range(0, len(embedding_texts), embedding_batch_size):
            batch_embedding_texts = embedding_texts[i: i + embedding_batch_size]
            batch_embeddings = await self.embedding_client.aembed_documents(
                batch_embedding_texts
            )
            embeddings.extend(batch_embeddings)
        return embeddings

    def _build_column_points(self, column_infos: list[ColumnInfo]) -> list[dict]:
        """为字段信息构造稳定的向量点定义。"""
        points: list[dict] = []
        for column_info in column_infos:
            points.append(
                {
                    "id": str(self._stable_point_id(f"column:{column_info.id}:name")),
                    "embedding_text": column_info.name,
                    "payload": column_info,
                }
            )
            points.append(
                {
                    "id": str(self._stable_point_id(f"column:{column_info.id}:description")),
                    "embedding_text": column_info.description,
                    "payload": column_info,
                }
            )
            for index, alias in enumerate(column_info.alias):
                points.append(
                    {
                        "id": str(
                            self._stable_point_id(f"column:{column_info.id}:alias:{index}")
                        ),
                        "embedding_text": alias,
                        "payload": column_info,
                    }
                )
        return points

    def _build_metric_points(self, metric_infos: list[MetricInfo]) -> list[dict]:
        """为指标信息构造稳定的向量点定义。"""
        points: list[dict] = []
        for metric_info in metric_infos:
            points.append(
                {
                    "id": str(self._stable_point_id(f"metric:{metric_info.id}:name")),
                    "embedding_text": metric_info.name,
                    "payload": metric_info,
                }
            )
            points.append(
                {
                    "id": str(self._stable_point_id(f"metric:{metric_info.id}:description")),
                    "embedding_text": metric_info.description,
                    "payload": metric_info,
                }
            )
            for index, alias in enumerate(metric_info.alias):
                points.append(
                    {
                        "id": str(
                            self._stable_point_id(f"metric:{metric_info.id}:alias:{index}")
                        ),
                        "embedding_text": alias,
                        "payload": metric_info,
                    }
                )
        return points

    def _stable_point_id(self, source: str) -> uuid.UUID:
        """为同一业务对象生成可重复计算的 Qdrant 点 ID。"""
        return uuid.uuid5(self._QDRANT_ID_NAMESPACE, source)

    @asynccontextmanager
    async def _transaction(self):
        """支持嵌套事务的上下文管理器。"""
        session = self.meta_mysql_repository.session
        if session.in_transaction():
            async with session.begin_nested():
                yield
        else:
            async with session.begin():
                yield

    async def _save_tables_to_meta_db(self, meta_config: MetaConfig) -> list[ColumnInfo]:
        """解析表配置并保存表、字段元信息到元数据库。

        Args:
            meta_config: 元数据配置对象。

        Returns:
            已构造并保存的字段信息列表。
        """
        table_infos: list[TableInfo] = []
        column_infos: list[ColumnInfo] = []

        for table in meta_config.tables:
            # 构造TableInfo实例
            table_info = TableInfo(
                id=table.name,
                name=table.name,
                role=table.role,
                description=table.description,
            )
            table_infos.append(table_info)

            # 查询该表的所有字段类型
            column_types: dict[str, str] = await self.dw_repository.get_column_types(table.name)
            for column in table.columns:
                # 查询该字段的部分取值作为示例
                column_values: list = await self.dw_repository.get_column_values(table.name, column.name, 10)
                # 构造ColumnInfo实例
                column_info = ColumnInfo(
                    id=f"{table.name}.{column.name}",
                    name=column.name,
                    type=column_types[column.name],
                    role=column.role,
                    examples=column_values,
                    description=column.description,
                    alias=column.alias,
                    table_id=table.name,
                )
                column_infos.append(column_info)

        # 保存表信息和字段信息到元数据数据库
        async with self._transaction():
            await self.meta_mysql_repository.save_table_infos(table_infos)
            await self.meta_mysql_repository.save_column_infos(column_infos)

        return column_infos

    async def _save_column_info_to_qdrant(self, column_infos: list[ColumnInfo]):
        """为字段元信息生成向量并写入 Qdrant。

        Args:
            column_infos: 字段信息列表。
        """
        if not column_infos:
            return

        # 确保column_info的collection存在
        await self.column_qdrant_repository.ensure_collection()

        points = self._build_column_points(column_infos)
        embedding_texts = [point["embedding_text"] for point in points]
        embeddings = await self._embed_texts(embedding_texts)
        ids = [point["id"] for point in points]
        payloads = [point["payload"] for point in points]

        # 保存数据到qdrant
        await self.column_qdrant_repository.upsert(ids, embeddings, payloads)

    async def _save_value_info_to_es(
            self, meta_config: MetaConfig, column_infos: list[ColumnInfo]
    ):
        """为需要同步的字段取值建立 Elasticsearch 全文索引。

        Args:
            meta_config: 元数据配置对象。
            column_infos: 已保存的字段信息列表。
        """
        # 取保index存在
        await self.value_es_repository.ensure_index()

        # 获取需要同步取值的列
        column2sync: dict[str, bool] = {}
        for table in meta_config.tables:
            for column in table.columns:
                column2sync[f"{table.name}.{column.name}"] = column.sync

        # 构造ValueInfo列表
        value_infos: list[ValueInfo] = []
        for column_info in column_infos:
            sync = column2sync[column_info.id]
            if sync:
                # 查询这个列的所有取值
                table_name = column_info.table_id
                column_name = column_info.name
                values = await self.dw_repository.get_column_values(
                    table_name, column_name, 100000
                )
                current_value_infos = [
                    ValueInfo(
                        id=f"{column_info.id}.{value}",
                        value=value,
                        column_id=column_info.id,
                    )
                    for value in values
                ]
                value_infos.extend(current_value_infos)
        # 批量保存到Elasticsearch
        await self.value_es_repository.index(value_infos)

    async def _save_metrics_to_meta_db(self, meta_config: MetaConfig) -> list[MetricInfo]:
        """解析指标配置并保存指标及字段映射到元数据库。

        Args:
            meta_config: 元数据配置对象。

        Returns:
            已构造并保存的指标信息列表。
        """
        metric_infos: list[MetricInfo] = []
        column_metrics: list[ColumnMetric] = []
        for metric in meta_config.metrics:
            # 构造MetricInfo数据
            metric_info = MetricInfo(
                id=metric.name,
                name=metric.name,
                description=metric.description,
                relevant_columns=metric.relevant_columns,
                alias=metric.alias,
                sql_examples=metric.sql_examples,
            )
            metric_infos.append(metric_info)

            for relevant_column in metric.relevant_columns:
                # 构造ColumnMetric数据
                column_metric = ColumnMetric(
                    column_id=relevant_column, metric_id=metric.name
                )
                column_metrics.append(column_metric)
        # 保存到元数据数据库
        async with self._transaction():
            await self.meta_mysql_repository.save_metric_infos(metric_infos)
            await self.meta_mysql_repository.save_column_metrics(column_metrics)

        return metric_infos

    async def _save_metric_info_to_qdrant(self, metric_infos: list[MetricInfo]):
        """为指标信息生成向量并写入 Qdrant。

        Args:
            metric_infos: 指标信息列表。
        """
        if not metric_infos:
            return

        # 确保collection存在
        await self.metric_qdrant_repository.ensure_collection()

        points = self._build_metric_points(metric_infos)
        ids = [point["id"] for point in points]
        embeddings = await self._embed_texts(
            [point["embedding_text"] for point in points]
        )
        payloads = [point["payload"] for point in points]

        # 保存数据到qdrant
        await self.metric_qdrant_repository.upsert(ids, embeddings, payloads)

    async def build(self, config_path: Path, progress_callback: Callable[[int, str], Any] = None):
        """按配置构建完整的元数据知识库。

        Args:
            config_path: 元数据配置文件路径。
            progress_callback: 进度回调函数，接收 (百分比, 日志内容)。
        """

        async def _log(percent: int, message: str):
            logger.info(f"[{percent}%] {message}")
            if progress_callback:
                if inspect.iscoroutinefunction(progress_callback):
                    await progress_callback(percent, message)
                else:
                    progress_callback(percent, message)

        # 1.加载配置文件
        await _log(5, "正在加载 YAML 配置文件...")
        context = OmegaConf.load(config_path)
        schema = OmegaConf.structured(MetaConfig)
        meta_config: MetaConfig = OmegaConf.to_object(OmegaConf.merge(schema, context))

        # 2.处理表信息
        if meta_config.tables:
            total_tables = len(meta_config.tables)
            await _log(10, f"发现 {total_tables} 张待处理表，开始同步元数据...")
            # 2.1 保存表信息到meta数据库
            column_infos = await self._save_tables_to_meta_db(meta_config)
            await _log(30, "表结构与字段元数据已保存至 MySQL")

            # 2.2 为字段信息建立向量索引
            await _log(40, "正在为字段生成 Embedding 并写入向量库...")
            await self._save_column_info_to_qdrant(column_infos)
            await _log(60, "字段向量索引构建完成")

            # 2.3 为字段取值建立全文索引
            await _log(70, "正在扫描数据样本并构建全文搜索索引 (ES)...")
            await self._save_value_info_to_es(meta_config, column_infos)
            await _log(80, "字段取值全文索引构建完成")

        # 3.处理指标信息
        if meta_config.metrics:
            await _log(85, f"发现 {len(meta_config.metrics)} 个指标，开始同步...")
            # 3.1 保存指标信息到meta数据库
            metric_infos = await self._save_metrics_to_meta_db(meta_config)
            await _log(90, "指标定义已保存至 MySQL")

            # 3.2 为指标信息建立向量索引
            await _log(95, "正在为指标生成 Embedding...")
            await self._save_metric_info_to_qdrant(metric_infos)
            await _log(98, "指标向量索引构建完成")

        await _log(100, "元数据知识库构建成功！")
