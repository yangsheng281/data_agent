from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class UserTablePermission:
    id: int
    user_id: str
    table_id: str
    created_at: datetime


@dataclass
class UserColumnDeny:
    id: int
    user_id: str
    column_id: str
    created_at: datetime


@dataclass
class UserPermissionSummary:
    """某用户的完整权限摘要，用于 API 响应和权限检查。"""

    user_id: str
    user_name: str | None
    role: str
    allowed_table_ids: list[str] = field(default_factory=list)
    denied_column_ids: list[str] = field(default_factory=list)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"
