from dataclasses import asdict
from typing import Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    MatchValue,
    PointStruct,
    VectorParams,
    WriteOrdering,
)

from app.conf.app_config import app_config
from app.entities.skill import SkillKnowledge
from app.repositories.qdrant.point_ids import KIND_FIELD, kind_filter, point_id


class SkillKnowledgeQdrantRepository:
    kind: str = "skill_knowledge"
    default_collection_name: str = 'data-agent-skill-knowledge'

    def __init__(self, client: AsyncQdrantClient):
        self.client = client
        self.collection_name = app_config.qdrant.collection or self.default_collection_name

    async def ensure_collection(self):
        """确保 collection 存在，不存在则创建。"""
        if not await self.client.collection_exists(self.collection_name):
            await self.client.create_collection(
                self.collection_name,
                vectors_config=VectorParams(
                    size=app_config.qdrant.embedding_size,
                    distance=Distance.COSINE
                )
            )

    async def upsert(self, ids: list[str], embeddings: list[list[float]], payloads: list[SkillKnowledge],
                     batch_size: int = 20):
        """批量写入或更新技能知识的向量数据。"""
        zipped = list(zip(ids, embeddings, payloads))
        for i in range(0, len(zipped), batch_size):
            batch = zipped[i:i + batch_size]
            batch_points = [
                PointStruct(
                    id=point_id(id),
                    vector=embedding,
                    payload={KIND_FIELD: self.kind, **asdict(payload)}
                ) for id, embedding, payload in batch
            ]
            await self.client.upsert(
                collection_name=self.collection_name,
                points=batch_points,
                wait=True,
                ordering=WriteOrdering.STRONG,
            )

    async def search(self, 
                     embedding: list[float], 
                     skill_id: Optional[str] = None,
                     score_threshold: float = 0.5, 
                     limit: int = 5) -> list[SkillKnowledge]:
        """向量相似度检索技能知识。

        Args:
            embedding: 查询向量。
            skill_id: 可选的技能 ID 过滤。
            score_threshold: 相似度阈值，默认 0.5。
            limit: 返回数量，默认 5。
        """
        must_conditions = []
        if skill_id:
            must_conditions.append(
                FieldCondition(
                    key="skill_id",
                    match=MatchValue(value=skill_id)
                )
            )
        query_filter = kind_filter(self.kind, must_conditions)

        result = await self.client.query_points(
            collection_name=self.collection_name,
            query=embedding,
            query_filter=query_filter,
            score_threshold=score_threshold,
            limit=limit
        )
        
        knowledges = []
        for point in result.points:
            payload = point.payload
            knowledge = SkillKnowledge(
                id=payload['id'],
                skill_id=payload['skill_id'],
                content=payload['content'],
                metadata=payload.get('metadata', {}),
                score=point.score
            )
            knowledges.append(knowledge)
        return knowledges

    async def list_by_skill_id(self, skill_id: str, limit: int = 100) -> list[SkillKnowledge]:
        """获取指定技能的所有知识分片。"""
        if not await self.client.collection_exists(self.collection_name):
            return []
            
        result, _ = await self.client.scroll(
            collection_name=self.collection_name,
            scroll_filter=kind_filter(
                self.kind,
                [
                    FieldCondition(
                        key="skill_id",
                        match=MatchValue(value=skill_id)
                    )
                ],
            ),
            limit=limit,
            with_payload=True,
            with_vectors=False
        )
        
        knowledges = []
        for point in result:
            payload = point.payload
            knowledge = SkillKnowledge(
                id=payload['id'],
                skill_id=payload['skill_id'],
                content=payload['content'],
                metadata=payload.get('metadata', {}),
                score=None
            )
            knowledges.append(knowledge)
        return knowledges

    async def delete_by_filter(self, skill_id: str, source: Optional[str] = None):
        """删除指定技能的知识点，可选按来源过滤。collection 不存在时直接跳过。"""
        if not await self.client.collection_exists(self.collection_name):
            return

        must_conditions = [
            FieldCondition(
                key="skill_id",
                match=MatchValue(value=skill_id)
            )
        ]
        if source:
            must_conditions.append(
                FieldCondition(
                    key="metadata.source",
                    match=MatchValue(value=source)
                )
            )

        await self.client.delete(
            collection_name=self.collection_name,
            points_selector=kind_filter(self.kind, must_conditions),
            wait=True
        )
