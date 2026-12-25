from redis.asyncio import Redis

from app.conf.app_config import RedisConfig, app_config


class RedisClientManager:
    """平台 redis 客户端（凭证为 username/password）。"""

    def __init__(self, config: RedisConfig):
        self.config = config
        self.client: Redis | None = None

    def get_url(self) -> str:
        return self.config.url()

    def init(self):
        if not self.config.host:
            raise RuntimeError("Redis 地址未配置（REDIS_ENDPOINTS 为空）")
        self.client = Redis.from_url(self.get_url())

    async def close(self):
        if self.client is None:
            return
        client = self.client
        self.client = None
        await client.aclose()


redis_client_manager = RedisClientManager(app_config.redis)
