from langchain_openai import OpenAIEmbeddings

from app.conf.app_config import EmbeddingConfig, app_config
from app.clients.local_embeddings import LocalHashEmbeddings


class EmbeddingManager:
    """向量化模型客户端（OpenAI 兼容网关，由使用方提供）。"""

    def __init__(self, config: EmbeddingConfig):
        self.config = config
        self.client: OpenAIEmbeddings | None = None

    def init(self):
        if self.config.provider == "local":
            self.client = LocalHashEmbeddings(
                dimensions=self.config.dimensions or 1024
            )
            return
        if not self.config.base_url:
            raise RuntimeError("向量化模型地址未配置（EMBEDDING_BASE_URL 为空）")
        kwargs = {
            "model": self.config.model,
            # 部分内网网关不校验 key；未提供时用占位串避免 langchain 构造期报错。
            "api_key": self.config.api_key or "not-needed",
            "base_url": self.config.base_url,
            "chunk_size": self.config.chunk_size,
            "max_retries": self.config.max_retries,
            "request_timeout": self.config.request_timeout,
            "check_embedding_ctx_length": self.config.check_embedding_ctx_length,
        }
        if self.config.dimensions:
            kwargs["dimensions"] = self.config.dimensions
        if self.config.encoding_format:
            kwargs["model_kwargs"] = {"encoding_format": self.config.encoding_format}
        self.client = OpenAIEmbeddings(**kwargs)


embedding_client_manager = EmbeddingManager(app_config.embedding)
