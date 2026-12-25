from dataclasses import dataclass
from datetime import datetime


@dataclass
class ConversationSession:
    id: int
    user_id: int
    thread_id: str
    checkpoint_thread_id: str
    session_title: str | None
    session_status: str
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime
