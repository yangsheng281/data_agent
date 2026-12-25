from dataclasses import dataclass
from datetime import datetime


@dataclass
class User:
    id: int
    user_id: str
    created_at: datetime
    updated_at: datetime
    user_name: str | None = None
    phone: str | None = None
    password_hash: str | None = None
    status: str = "active"
    role: str = "user"
    last_login_at: datetime | None = None
