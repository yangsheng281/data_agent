import logging
from dataclasses import asdict

from elasticsearch import AsyncElasticsearch

from app.conf.app_config import app_config
from app.entities.value_info import ValueInfo

logger = logging.getLogger(__name__)


class ValueESRepository:
    index_mappings = {
        "dynamic": False,
        "properties": {
            "id": {"type": "keyword"},
            "value": {"type": "text", "analyzer": "ik_max_word", "search_analyzer": "ik_max_word"},
            "column_id": {"type": "keyword"}
        }
    }

    def __init__(self, client: AsyncElasticsearch):
        self.client = client
        # 索引名来自配置（ES_INDEX_NAME），沙箱里平台 es key 通常没有建索引权限
        self.index_name = app_config.es.index_name or 'data_agent'
        self.write_enabled = True

    async def ensure_index(self) -> bool:
        """确保索引存在，不存在则创建。

        使用 IK 中文分词器（ik_max_word）对 value 字段进行分词。

        平台的 es key 可能不带 ``create_index`` 权限（PermissionDenied 403），此时
        只告警并置为降级状态，不阻断元数据同步主流程：取值全文索引不可用，
        recall_value 会退化为无结果。
        """
        try:
            if await self.client.indices.exists(index=self.index_name):
                return True
            await self.client.indices.create(index=self.index_name, mappings=self.index_mappings)
            return True
        except Exception as exc:  # noqa: BLE001 - 外部检索不可用时降级而非中断
            self.write_enabled = False
            logger.warning(
                "es 索引 %s 不可用（无建索引权限或集群不可达），取值全文索引降级：%s",
                self.index_name,
                exc,
            )
            return False

    async def index(self, value_infos: list[ValueInfo], batch_size=20):
        """批量索引值信息到 ES。

        Args:
            value_infos: 值信息实体列表。
            batch_size: 每批写入数量，默认 20。
        """
        if not self.write_enabled:
            return
        for i in range(0, len(value_infos), batch_size):
            batch = value_infos[i:i + batch_size]
            operations = []
            for value_info in batch:
                operations.append({"index": {"_index": self.index_name, "_id": value_info.id}})
                operations.append(asdict(value_info))
            try:
                response = await self.client.bulk(operations=operations)
            except Exception as exc:  # noqa: BLE001 - 同上，降级不阻断
                self.write_enabled = False
                logger.warning("es 写入失败，取值全文索引降级：%s", exc)
                return
            if response.get("errors"):
                self.write_enabled = False
                logger.warning("es 写入存在失败项，取值全文索引降级：%s", response["errors"][:1])
                return

    async def search(self, keyword: str, score_threshold: float = 0.6, limit: int = 5) -> list[ValueInfo]:
        """中文分词搜索值信息。

        使用 IK 分词器对 keyword 进行分词后匹配 value 字段。

        Args:
            keyword: 搜索关键词。
            score_threshold: 最低分数阈值，默认 0.6。
            limit: 返回数量，默认 5。

        Returns:
            匹配的值信息列表。
        """
        if not self.write_enabled:
            return []
        try:
            result = await self.client.search(index=self.index_name,
                                              query={
                                                  "match": {
                                                      "value": keyword
                                                  }
                                              },
                                              min_score=score_threshold,
                                              size=limit)
        except Exception as exc:  # noqa: BLE001 - 检索不可用时返回空结果
            self.write_enabled = False
            logger.warning("es 检索失败，取值召回降级为空结果：%s", exc)
            return []
        return [ValueInfo(**hit['_source']) for hit in result['hits']['hits']]
