from typing import Optional

from qdrant_client import AsyncQdrantClient

from app.conf.app_config import QdrantConfig, app_config


class QdrantClientManager:
    """平台 qdrant 向量库客户端（凭证为 API Key / JWT）。"""

    def __init__(self, qdrant_config: QdrantConfig):
        self.qdrant_config = qdrant_config
        self.client: Optional[AsyncQdrantClient] = None

    def init(self):
        if not self.qdrant_config.host:
            raise RuntimeError("Qdrant 地址未配置（QDRANT_ENDPOINTS 为空）")
        common = {
            "api_key": self.qdrant_config.api_key or None,
            # 平台端点版本探测不可达时不做兼容性校验，避免客户端构造失败
            "check_compatibility": False,
            "timeout": self.qdrant_config.timeout,
        }
        if self.qdrant_config.grpc:
            # 平台 qdrant 端点只提供 gRPC：走 REST 会 TCP 连上但被直接断开
            self.client = AsyncQdrantClient(
                host=self.qdrant_config.host,
                port=self.qdrant_config.port,
                prefer_grpc=True,
                https=False,
                **common,
            )
        else:
            self.client = AsyncQdrantClient(
                url=self.qdrant_config.url(),
                **common,
            )

    async def close(self):
        if self.client is None:
            return
        client = self.client
        self.client = None
        await client.close()


qdrant_client_manager = QdrantClientManager(app_config.qdrant)
