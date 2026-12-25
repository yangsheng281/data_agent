from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class ConversationMessage:
    id: int
    session_id: int
    turn_number: int
    message_role: str
    content: str
    resolved_query: str | None
    generated_sql: str | None
    sql_result: list[dict[str, Any]] | None
    created_at: datetime
