"""缓存工具。"""

import time
from typing import Any


class TTLMemoryCache:
    """短期 TTL 内存缓存。

    该实现为进程内状态，适用于本地开发或单进程部署。
    生产环境多副本部署建议替换为 Redis 缓存。
    """

    def __init__(self, default_ttl_seconds: int = 60) -> None:
        self.default_ttl_seconds = default_ttl_seconds
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        """读取缓存值，过期自动清理。

        Args:
            key: 缓存键。

        Returns:
            未过期返回缓存值；过期或不存在返回 None。
        """
        value = self._store.get(key)
        if value is None:
            return None
        expires_at, payload = value
        if expires_at <= time.time():
            self._store.pop(key, None)
            return None
        return payload

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        """写入缓存值并设置 TTL。

        Args:
            key: 缓存键。
            value: 缓存值。
            ttl_seconds: 可选 TTL（秒）。
        """
        ttl = ttl_seconds or self.default_ttl_seconds
        self._store[key] = (time.time() + ttl, value)
