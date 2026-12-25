"""权限管理请求/响应模型定义。"""

from app.schemas.common import BaseSchema


class ColumnBriefResponse(BaseSchema):
    id: str
    name: str
    description: str | None = None


class TableWithColumnsResponse(BaseSchema):
    id: str
    name: str
    description: str | None = None
    columns: list[ColumnBriefResponse]


class UserPermissionSummaryResponse(BaseSchema):
    """用户权限摘要响应体。"""

    user_id: str
    user_name: str | None = None
    role: str
    allowed_table_ids: list[str]
    denied_column_ids: list[str]

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class UpdateUserPermissionsRequest(BaseSchema):
    """更新用户权限请求体。"""

    allowed_table_ids: list[str]
    denied_column_ids: list[str]


class UpdateUserRoleRequest(BaseSchema):
    """更新用户角色请求体。"""

    role: str
