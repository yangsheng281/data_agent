from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class ConversationTurn:
    id: int
    user_id: str
    thread_id: str
    turn_number: int
    user_message: str
    assistant_message: str
    resolved_query: str
    generated_sql: str | None
    sql_result: list[dict[str, Any]] | None
    created_at: datetime
