from dataclasses import asdict

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams, WriteOrdering

from app.conf.app_config import app_config
from app.entities.column_info import ColumnInfo
from app.repositories.qdrant.point_ids import KIND_FIELD, kind_filter, point_id


class ColumnQdrantRepository:
    kind: str = "column"
    default_collection_name: str = 'data-agent-column'

    def __init__(self, client: AsyncQdrantClient):
        self.client = client
        # 平台只授权 scope 集合时，三个仓储共用它（用 kind 区分）
        self.collection_name = app_config.qdrant.collection or self.default_collection_name

    async def ensure_collection(self):
        """确保 collection 存在，不存在则创建。

        使用配置中的 embedding_size 和 COSINE 距离创建 collection。
        """
        if not await self.client.collection_exists(self.collection_name):
            await self.client.create_collection(self.collection_name,
                                                vectors_config=VectorParams(size=app_config.qdrant.embedding_size,
                                                                            distance=Distance.COSINE))

    async def upsert(self, ids: list[str], embeddings: list[list[float]], payloads: list[ColumnInfo],
                     batch_size: int = 20):
        """批量写入或更新列信息的向量数据。

        Args:
            ids: 点 ID 列表。
            embeddings: 向量列表。
            payloads: 列信息实体列表。
            batch_size: 每批写入数量，默认 20。
        """
        zipped = list(zip(ids, embeddings, payloads))
        for i in range(0, len(zipped), batch_size):
            batch = zipped[i:i + batch_size]
            batch_points = [
                PointStruct(
                    id=point_id(id),
                    vector=embedding,
                    payload={KIND_FIELD: self.kind, **asdict(payload)},
                ) for id, embedding, payload in batch
            ]
            await self.client.upsert(
                collection_name=self.collection_name,
                points=batch_points,
                wait=True,
                ordering=WriteOrdering.STRONG,
            )

    async def search(self, embedding: list[float], score_threshold: float = 0.6, limit: int = 5) -> list[ColumnInfo]:
        """向量相似度检索列信息。

        Args:
            embedding: 查询向量。
            score_threshold: 相似度阈值，默认 0.6。
            limit: 返回数量，默认 5。

        Returns:
            匹配的列信息列表。
        """
        result = await self.client.query_points(collection_name=self.collection_name,
                                                query=embedding,
                                                query_filter=kind_filter(self.kind),
                                                score_threshold=score_threshold,
                                                limit=limit)
        columns = []
        for point in result.points:
            payload = {k: v for k, v in point.payload.items() if k != KIND_FIELD}
            columns.append(ColumnInfo(**payload))
        return columns
