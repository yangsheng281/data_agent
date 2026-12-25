"""Text2SQL 服务（API 层调用）。"""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from typing import Any

from app.core.cache import TTLMemoryCache
from app.core.exceptions import AppException
from app.services.conversation_session_service import ConversationSessionService, SessionIdentity


class Text2SQLApiService:
    """Text2SQL 业务服务，提供同步与 SSE 流式两种调用方式。"""

    def __init__(
        self,
        conversation_service: ConversationSessionService,
        cache: TTLMemoryCache,
    ) -> None:
        self.conversation_service = conversation_service
        self.cache = cache

    @staticmethod
    def _build_cache_key(user_id: str, thread_id: str, message: str) -> str:
        """构造短期缓存键，用于相同请求的去重/加速。"""
        raw_key = f"{user_id}:{thread_id}:{message}"
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    async def query(
        self,
        user_id: str,
        thread_id: str,
        message: str,
        timeout_seconds: int,
        use_cache: bool = True,
        export_path: str | None = None,
    ) -> dict[str, Any]:
        """同步执行 Text2SQL 请求并返回最终结果。

        Raises:
            AppException: 请求超时或无法获得最终结果时抛出。
        """
        cache_key = self._build_cache_key(user_id, thread_id, message)
        if use_cache:
            cached_result = self.cache.get(cache_key)
            if cached_result is not None:
                return {**cached_result, "cached": True}

        identity = SessionIdentity(user_id=user_id, thread_id=thread_id)
        final_payload: dict[str, Any] | None = None
        try:
            async with asyncio.timeout(timeout_seconds):
                async for chunk in self.conversation_service.chat(
                    identity, message, export_path=export_path
                ):
                    if chunk.get("type") == "final":
                        final_payload = dict(chunk["data"])
        except TimeoutError as exc:
            raise AppException(504, "TEXT2SQL_TIMEOUT", "Text2SQL 请求超时") from exc

        if final_payload is None:
            raise AppException(500, "TEXT2SQL_EMPTY_RESULT", "未获取到 Text2SQL 返回结果")

        self.cache.set(cache_key, final_payload)
        return {**final_payload, "cached": False}

    async def stream(
        self,
        user_id: str,
        thread_id: str,
        message: str,
        timeout_seconds: int,
        export_path: str | None = None,
    ) -> AsyncIterator[str]:
        """按 SSE 协议流式输出 Text2SQL 事件。"""
        identity = SessionIdentity(user_id=user_id, thread_id=thread_id)
        try:
            async with asyncio.timeout(timeout_seconds):
                async for chunk in self.conversation_service.chat(
                    identity, message, export_path=export_path
                ):
                    yield self._to_sse(chunk)
        except TimeoutError:
            yield self._to_sse({"type": "error", "data": {"message": "Text2SQL 请求超时"}})

    @staticmethod
    def _to_sse(chunk: dict[str, Any]) -> str:
        """将内部事件转换为 SSE 文本格式。"""
        event_type = str(chunk.get("type", "message"))
        data = json.dumps(chunk, ensure_ascii=False)
        return f"event: {event_type}\ndata: {data}\n\n"
