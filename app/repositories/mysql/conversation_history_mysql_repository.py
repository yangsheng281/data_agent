import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.entities.conversation_message import ConversationMessage
from app.entities.conversation_session import ConversationSession
from app.entities.conversation_turn import ConversationTurn
from app.entities.user import User


class ConversationHistoryMySQLRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def ensure_user(self, user_id: str, user_name: str | None = None) -> User:
        result = await self.session.execute(
            text(
                """
                SELECT id, user_id, user_name, created_at, updated_at
                FROM `user`
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user_id},
        )
        row = result.mappings().first()
        if row is None:
            await self.session.execute(
                text(
                    """
                    INSERT INTO `user` (user_id, user_name)
                    VALUES (:user_id, :user_name)
                    """
                ),
                {"user_id": user_id, "user_name": user_name},
            )
            await self.session.commit()
            return await self.get_user_by_user_id(user_id)

        if user_name is not None and row["user_name"] != user_name:
            await self.session.execute(
                text(
                    """
                    UPDATE `user`
                    SET user_name = :user_name,
                        updated_at = CURRENT_TIMESTAMP(3)
                    WHERE user_id = :user_id
                    """
                ),
                {"user_id": user_id, "user_name": user_name},
            )
            await self.session.commit()
            return await self.get_user_by_user_id(user_id)

        return User(**row)

    async def get_user_by_user_id(self, user_id: str) -> User:
        result = await self.session.execute(
            text(
                """
                SELECT id, user_id, user_name, created_at, updated_at
                FROM `user`
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user_id},
        )
        row = result.mappings().first()
        if row is None:
            raise ValueError(f"用户不存在: {user_id}")
        return User(**row)

    async def ensure_session(
            self,
            user_id: str,
            thread_id: str,
            checkpoint_thread_id: str,
            session_title: str | None = None,
    ) -> ConversationSession:
        user = await self.ensure_user(user_id)
        result = await self.session.execute(
            text(
                """
                SELECT
                    id,
                    user_id,
                    thread_id,
                    checkpoint_thread_id,
                    session_title,
                    session_status,
                    last_message_at,
                    created_at,
                    updated_at
                FROM conversation_session
                WHERE user_id = :user_id AND thread_id = :thread_id
                """
            ),
            {"user_id": user.id, "thread_id": thread_id},
        )
        row = result.mappings().first()
        if row is None:
            await self.session.execute(
                text(
                    """
                    INSERT INTO conversation_session (
                        user_id,
                        thread_id,
                        checkpoint_thread_id,
                        session_title
                    ) VALUES (
                        :user_id,
                        :thread_id,
                        :checkpoint_thread_id,
                        :session_title
                    )
                    """
                ),
                {
                    "user_id": user.id,
                    "thread_id": thread_id,
                    "checkpoint_thread_id": checkpoint_thread_id,
                    "session_title": session_title,
                },
            )
            await self.session.commit()
            return await self.get_session(user_id, thread_id)

        if (
                row["checkpoint_thread_id"] != checkpoint_thread_id
                or (session_title is not None and row["session_title"] != session_title)
        ):
            await self.session.execute(
                text(
                    """
                    UPDATE conversation_session
                    SET checkpoint_thread_id = :checkpoint_thread_id,
                        session_title = COALESCE(:session_title, session_title),
                        updated_at = CURRENT_TIMESTAMP(3)
                    WHERE id = :session_id
                    """
                ),
                {
                    "session_id": row["id"],
                    "checkpoint_thread_id": checkpoint_thread_id,
                    "session_title": session_title,
                },
            )
            await self.session.commit()
            return await self.get_session(user_id, thread_id)

        return ConversationSession(**row)

    async def create_or_get_session(
            self,
            user_id: str,
            thread_id: str,
            session_title: str | None = None,
    ) -> ConversationSession:
        """创建会话，若已存在则直接返回。"""
        return await self.ensure_session(
            user_id=user_id,
            thread_id=thread_id,
            checkpoint_thread_id=f"{user_id}::{thread_id}",
            session_title=session_title,
        )

    async def get_session(self, user_id: str, thread_id: str) -> ConversationSession:
        result = await self.session.execute(
            text(
                """
                SELECT
                    s.id,
                    s.user_id,
                    s.thread_id,
                    s.checkpoint_thread_id,
                    s.session_title,
                    s.session_status,
                    s.last_message_at,
                    s.created_at,
                    s.updated_at
                FROM conversation_session s
                JOIN `user` u ON u.id = s.user_id
                WHERE u.user_id = :user_id AND s.thread_id = :thread_id
                """
            ),
            {"user_id": user_id, "thread_id": thread_id},
        )
        row = result.mappings().first()
        if row is None:
            raise ValueError(f"会话不存在: {user_id}/{thread_id}")
        return ConversationSession(**row)

    async def list_sessions(
            self, user_id: str, page: int, page_size: int
    ) -> tuple[list[ConversationSession], int]:
        """按用户维度分页查询会话列表。"""
        user = await self.get_user_by_user_id(user_id)
        count_result = await self.session.execute(
            text(
                """
                SELECT COUNT(*)
                FROM conversation_session
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user.id},
        )
        total = int(count_result.scalar_one())
        result = await self.session.execute(
            text(
                """
                SELECT
                    id,
                    user_id,
                    thread_id,
                    checkpoint_thread_id,
                    session_title,
                    session_status,
                    last_message_at,
                    created_at,
                    updated_at
                FROM conversation_session
                WHERE user_id = :user_id
                ORDER BY COALESCE(last_message_at, created_at) DESC, id DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {
                "user_id": user.id,
                "limit": page_size,
                "offset": (page - 1) * page_size,
            },
        )
        items = [ConversationSession(**row) for row in result.mappings().fetchall()]
        return items, total

    async def update_session(
            self,
            user_id: str,
            thread_id: str,
            session_title: str | None = None,
            session_status: str | None = None,
    ) -> ConversationSession:
        """更新会话标题或状态。"""
        session_info = await self.get_session(user_id, thread_id)
        await self.session.execute(
            text(
                """
                UPDATE conversation_session
                SET session_title = COALESCE(:session_title, session_title),
                    session_status = COALESCE(:session_status, session_status),
                    updated_at = CURRENT_TIMESTAMP(3)
                WHERE id = :session_id
                """
            ),
            {
                "session_id": session_info.id,
                "session_title": session_title,
                "session_status": session_status,
            },
        )
        await self.session.commit()
        return await self.get_session(user_id, thread_id)

    async def _get_next_turn_number(self, session_id: int) -> int:
        result = await self.session.execute(
            text(
                """
                SELECT COALESCE(MAX(turn_number), 0) + 1 AS next_turn_number
                FROM conversation_message
                WHERE session_id = :session_id
                """
            ),
            {"session_id": session_id},
        )
        return result.scalar_one()

    async def append_turn(
            self,
            user_id: str,
            thread_id: str,
            checkpoint_thread_id: str,
            user_message: str,
            assistant_message: str,
            resolved_query: str,
            generated_sql: str | None,
            sql_result: list[dict[str, Any]] | None,
    ) -> int:
        session_info = await self.ensure_session(
            user_id=user_id,
            thread_id=thread_id,
            checkpoint_thread_id=checkpoint_thread_id,
        )
        turn_number = await self._get_next_turn_number(session_info.id)

        sql_result_json = (
            json.dumps(sql_result, ensure_ascii=False)
            if sql_result is not None
            else None
        )

        await self.session.execute(
            text(
                """
                INSERT INTO conversation_message (
                    session_id,
                    turn_number,
                    message_role,
                    content
                ) VALUES (
                    :session_id,
                    :turn_number,
                    'user',
                    :user_message
                )
                """
            ),
            {
                "session_id": session_info.id,
                "turn_number": turn_number,
                "user_message": user_message,
            },
        )
        await self.session.execute(
            text(
                """
                INSERT INTO conversation_message (
                    session_id,
                    turn_number,
                    message_role,
                    content,
                    resolved_query,
                    generated_sql,
                    sql_result
                ) VALUES (
                    :session_id,
                    :turn_number,
                    'assistant',
                    :assistant_message,
                    :resolved_query,
                    :generated_sql,
                    :sql_result
                )
                """
            ),
            {
                "session_id": session_info.id,
                "turn_number": turn_number,
                "assistant_message": assistant_message,
                "resolved_query": resolved_query,
                "generated_sql": generated_sql,
                "sql_result": sql_result_json,
            },
        )
        await self.session.execute(
            text(
                """
                UPDATE conversation_session
                SET last_message_at = CURRENT_TIMESTAMP(3),
                    updated_at = CURRENT_TIMESTAMP(3)
                WHERE id = :session_id
                """
            ),
            {"session_id": session_info.id},
        )
        await self.session.commit()
        return turn_number

    async def list_messages(self, user_id: str, thread_id: str) -> list[ConversationMessage]:
        session_info = await self.get_session(user_id, thread_id)
        result = await self.session.execute(
            text(
                """
                SELECT
                    id,
                    session_id,
                    turn_number,
                    message_role,
                    content,
                    resolved_query,
                    generated_sql,
                    sql_result,
                    created_at
                FROM conversation_message
                WHERE session_id = :session_id
                ORDER BY turn_number, id
                """
            ),
            {"session_id": session_info.id},
        )
        messages: list[ConversationMessage] = []
        for row in result.mappings().fetchall():
            data = dict(row)
            if isinstance(data["sql_result"], str):
                data["sql_result"] = json.loads(data["sql_result"])
            messages.append(ConversationMessage(**data))
        return messages

    async def list_turns(self, user_id: str, thread_id: str) -> list[ConversationTurn]:
        messages = await self.list_messages(user_id, thread_id)
        message_by_turn: dict[int, dict[str, ConversationMessage]] = {}
        for message in messages:
            if message.turn_number not in message_by_turn:
                message_by_turn[message.turn_number] = {}
            message_by_turn[message.turn_number][message.message_role] = message

        turns: list[ConversationTurn] = []
        for turn_number in sorted(message_by_turn):
            grouped_messages = message_by_turn[turn_number]
            user_message = grouped_messages["user"]
            assistant_message = grouped_messages["assistant"]
            turns.append(
                ConversationTurn(
                    id=assistant_message.id,
                    user_id=user_id,
                    thread_id=thread_id,
                    turn_number=turn_number,
                    user_message=user_message.content,
                    assistant_message=assistant_message.content,
                    resolved_query=assistant_message.resolved_query or "",
                    generated_sql=assistant_message.generated_sql,
                    sql_result=assistant_message.sql_result,
                    created_at=assistant_message.created_at,
                )
            )
        return turns

    async def list_turns_paginated(
            self,
            user_id: str,
            thread_id: str,
            page: int,
            page_size: int,
    ) -> tuple[list[ConversationTurn], int]:
        """分页查询单个会话的轮次记录。"""
        session_info = await self.get_session(user_id, thread_id)
        count_result = await self.session.execute(
            text(
                """
                SELECT COUNT(DISTINCT turn_number)
                FROM conversation_message
                WHERE session_id = :session_id
                """
            ),
            {"session_id": session_info.id},
        )
        total = int(count_result.scalar_one())
        result = await self.session.execute(
            text(
                """
                SELECT
                    turn_number,
                    MAX(CASE WHEN message_role = 'user' THEN content END) AS user_message,
                    MAX(CASE WHEN message_role = 'assistant' THEN content END) AS assistant_message,
                    MAX(CASE WHEN message_role = 'assistant' THEN resolved_query END) AS resolved_query,
                    MAX(CASE WHEN message_role = 'assistant' THEN generated_sql END) AS generated_sql,
                    MAX(CASE WHEN message_role = 'assistant' THEN sql_result END) AS sql_result,
                    MAX(created_at) AS created_at
                FROM conversation_message
                WHERE session_id = :session_id
                GROUP BY turn_number
                ORDER BY turn_number DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {
                "session_id": session_info.id,
                "limit": page_size,
                "offset": (page - 1) * page_size,
            },
        )
        turns: list[ConversationTurn] = []
        for row in result.mappings().fetchall():
            data = dict(row)
            sql_result = data.get("sql_result")
            if isinstance(sql_result, str):
                sql_result = json.loads(sql_result)
            turns.append(
                ConversationTurn(
                    id=0,
                    user_id=user_id,
                    thread_id=thread_id,
                    turn_number=data["turn_number"],
                    user_message=data["user_message"] or "",
                    assistant_message=data["assistant_message"] or "",
                    resolved_query=data["resolved_query"] or "",
                    generated_sql=data["generated_sql"],
                    sql_result=sql_result,
                    created_at=data["created_at"],
                )
            )
        return turns, total

    async def delete_session(self, user_id: str, thread_id: str):
        try:
            session_info = await self.get_session(user_id, thread_id)
        except ValueError:
            return
        await self.session.execute(
            text(
                """
                DELETE FROM conversation_session
                WHERE id = :session_id
                """
            ),
            {"session_id": session_info.id},
        )
        await self.session.commit()
