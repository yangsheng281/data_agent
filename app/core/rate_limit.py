"""接口限流工具。"""

import time
from collections import defaultdict, deque

from app.core.exceptions import AppException


class RateLimiter:
    """内存滑动窗口限流器。

    该实现为进程内状态，适用于本地开发或单进程部署。
    生产环境多副本部署建议替换为 Redis 限流器。
    """

    def __init__(self) -> None:
        self._records: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        """校验当前请求是否超出频率限制。

        Args:
            key: 限流桶标识。
            limit: 窗口内最大请求次数。
            window_seconds: 窗口大小（秒）。

        Raises:
            AppException: 超出限制时抛出。
        """
        now = time.time()
        record = self._records[key]
        boundary = now - window_seconds
        while record and record[0] <= boundary:
            record.popleft()
        if len(record) >= limit:
            raise AppException(429, "RATE_LIMITED", "请求过于频繁，请稍后重试")
        record.append(now)
