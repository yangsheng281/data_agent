"""会话管理服务（API 层调用）。"""

import uuid

from app.entities.conversation_session import ConversationSession
from app.entities.conversation_turn import ConversationTurn
from app.repositories.mysql.conversation_history_mysql_repository import (
    ConversationHistoryMySQLRepository,
)
from app.services.conversation_session_service import (
    ConversationSessionService,
    SessionIdentity,
)


class SessionApiService:
    """会话相关业务服务，负责会话 CRUD 与历史消息分页。

    Args:
        repository: 会话/消息历史的持久化访问。
        conversation_service: 基于 LangGraph 的对话运行时服务（用于重置短期记忆）。
    """

    def __init__(
        self,
        repository: ConversationHistoryMySQLRepository,
        conversation_service: ConversationSessionService,
    ) -> None:
        self.repository = repository
        self.conversation_service = conversation_service

    async def create_session(
        self,
        user_id: str,
        session_title: str | None,
        thread_id: str | None,
    ) -> ConversationSession:
        """创建会话。

        Args:
            user_id: 业务用户编号。
            session_title: 可选会话标题。
            thread_id: 可选线程编号，不传则自动生成。

        Returns:
            创建后的会话实体。
        """
        real_thread_id = thread_id or uuid.uuid4().hex
        return await self.repository.create_or_get_session(
            user_id=user_id,
            thread_id=real_thread_id,
            session_title=session_title,
        )

    async def list_sessions(
        self,
        user_id: str,
        page: int,
        page_size: int,
    ) -> tuple[list[ConversationSession], int]:
        """分页查询当前用户的会话列表。"""
        return await self.repository.list_sessions(
            user_id=user_id, page=page, page_size=page_size
        )

    async def get_session(self, user_id: str, thread_id: str) -> ConversationSession:
        """查询单个会话。"""
        return await self.repository.get_session(user_id=user_id, thread_id=thread_id)

    async def update_session(
        self,
        user_id: str,
        thread_id: str,
        session_title: str | None,
        session_status: str | None,
    ) -> ConversationSession:
        """更新会话标题或状态。"""
        return await self.repository.update_session(
            user_id=user_id,
            thread_id=thread_id,
            session_title=session_title,
            session_status=session_status,
        )

    async def delete_session(self, user_id: str, thread_id: str) -> None:
        """删除会话并清空其短期记忆。"""
        await self.repository.delete_session(user_id=user_id, thread_id=thread_id)
        await self.conversation_service.reset_thread_memory(
            SessionIdentity(user_id=user_id, thread_id=thread_id)
        )

    async def list_turns(
        self,
        user_id: str,
        thread_id: str,
        page: int,
        page_size: int,
    ) -> tuple[list[ConversationTurn], int]:
        """分页查询会话内对话轮次记录。"""
        return await self.repository.list_turns_paginated(
            user_id=user_id,
            thread_id=thread_id,
            page=page,
            page_size=page_size,
        )
