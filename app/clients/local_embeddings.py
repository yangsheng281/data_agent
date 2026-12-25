"""本地确定性向量化（无外部依赖，PoC 兜底）。

当沙箱内没有可用的内网 embedding 服务时，用它让向量检索链路（qdrant 写入与
召回）可以真正跑起来：按 token 哈希投影到固定维度并做 L2 归一化。

注意：语义质量远低于真实 embedding 模型，召回结果只保证“机制可用”，不保证
语义相关性；拿到内网 embedding 服务后把 EMBEDDING_PROVIDER 切回 openai 即可。
"""

import hashlib
import math
import re

from langchain_core.embeddings import Embeddings


class LocalHashEmbeddings(Embeddings):
    def __init__(self, dimensions: int = 1024):
        self.dimensions = dimensions

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        tokens = re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]+", text or "")
        if not tokens:
            tokens = [""]
        for token in tokens:
            digest = hashlib.sha1(token.lower().encode("utf-8")).digest()
            index = int.from_bytes(digest[0:4], "big") % self.dimensions
            second = int.from_bytes(digest[4:8], "big") % self.dimensions
            sign = 1.0 if digest[8] % 2 == 0 else -1.0
            vec[index] += 1.0
            vec[second] += 0.5 * sign
        norm = math.sqrt(sum(value * value for value in vec)) or 1.0
        return [value / norm for value in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)
