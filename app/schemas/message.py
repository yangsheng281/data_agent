"""聊天消息与历史记录相关模型定义。"""

from datetime import datetime
from typing import Any

from pydantic import Field

from app.schemas.common import BaseSchema


class MessageCreateRequest(BaseSchema):
    """会话内发送消息请求体。"""

    message: str = Field(min_length=1, max_length=4000, description="自然语言问题")
    timeout_seconds: int = Field(default=60, ge=5, le=180)
    use_cache: bool = Field(default=True)
    # 提数落盘路径（可选）：目录或 .csv 文件，空 = 只在线展示
    export_path: str | None = Field(default=None, max_length=260)


class ConversationTurnResponse(BaseSchema):
    """对话轮次响应体。"""

    turn_number: int
    user_message: str
    assistant_message: str
    resolved_query: str
    generated_sql: str | None = None
    sql_result: list[dict[str, Any]] | None = None
    created_at: datetime
