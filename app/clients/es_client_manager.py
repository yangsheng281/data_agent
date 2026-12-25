from elasticsearch import AsyncElasticsearch

from app.conf.app_config import ESConfig, app_config


class ESClientManager:
    """平台 es 全文检索客户端（凭证为 API Key）。"""

    def __init__(self, config: ESConfig):
        self.client: AsyncElasticsearch | None = None
        self.config: ESConfig = config

    def init(self):
        if not self.config.host:
            raise RuntimeError("Elasticsearch 地址未配置（ES_ENDPOINTS 为空）")
        kwargs = {}
        if self.config.api_key:
            kwargs["api_key"] = self.config.api_key
        self.client = AsyncElasticsearch(hosts=[self.config.url()], **kwargs)

    async def close(self):
        if self.client is None:
            return
        client = self.client
        self.client = None
        await client.close()


es_client_manager = ESClientManager(app_config.es)
