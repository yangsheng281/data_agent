"""会话相关请求/响应模型定义。"""

from datetime import datetime

from pydantic import Field

from app.schemas.common import BaseSchema


class SessionCreateRequest(BaseSchema):
    """创建会话请求体。"""

    thread_id: str | None = Field(default=None, min_length=1, max_length=64)
    session_title: str | None = Field(default=None, max_length=255)


class SessionUpdateRequest(BaseSchema):
    """更新会话请求体。"""

    session_title: str | None = Field(default=None, max_length=255)
    session_status: str | None = Field(default=None, max_length=32)


class SessionResponse(BaseSchema):
    """会话响应体。"""

    thread_id: str
    session_title: str | None = None
    session_status: str
    checkpoint_thread_id: str
    last_message_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
