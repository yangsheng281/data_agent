from app.core.exceptions import AppException
from app.entities.column_info import ColumnInfo
from app.entities.permission import UserPermissionSummary
from app.entities.table_info import TableInfo
from app.repositories.mysql.permission_mysql_repository import PermissionMySQLRepository


class PermissionService:
    """用户权限管理服务。

    权限模型：
    - 管理员（role=admin）：绕过所有过滤，访问全部表和字段。
    - 普通用户（role=user）：只能访问被明确授权的表（白名单），
      在已授权表中还可进一步屏蔽特定字段（黑名单）。
    """

    def __init__(self, repository: PermissionMySQLRepository) -> None:
        self.repository = repository

    async def list_user_permissions(self) -> list[UserPermissionSummary]:
        """列出所有用户及其权限摘要（管理员专用）。"""
        return await self.repository.list_user_permission_summaries()

    async def get_user_permissions(self, user_id: str) -> UserPermissionSummary:
        """查询指定用户的权限摘要。"""
        summary = await self.repository.get_user_permission_summary(user_id)
        if summary is None:
            raise AppException(404, "USER_NOT_FOUND", "用户不存在")
        return summary

    async def update_user_permissions(
        self,
        target_user_id: str,
        allowed_table_ids: list[str],
        denied_column_ids: list[str],
    ) -> UserPermissionSummary:
        """全量更新目标用户的权限配置（管理员专用）。"""
        summary = await self.repository.get_user_permission_summary(target_user_id)
        if summary is None:
            raise AppException(404, "USER_NOT_FOUND", "目标用户不存在")
        if summary.is_admin:
            raise AppException(400, "CANNOT_RESTRICT_ADMIN", "不能限制管理员的访问权限")
        await self.repository.set_table_permissions(target_user_id, allowed_table_ids)
        await self.repository.set_column_denies(target_user_id, denied_column_ids)
        summary.allowed_table_ids = allowed_table_ids
        summary.denied_column_ids = denied_column_ids
        return summary

    async def update_user_role(
        self,
        operator_user_id: str,
        target_user_id: str,
        role: str,
    ) -> UserPermissionSummary:
        """更新用户角色（管理员专用）。不允许自降权限。"""
        if role not in ("admin", "user"):
            raise AppException(400, "INVALID_ROLE", "角色必须为 admin 或 user")
        if operator_user_id == target_user_id and role != "admin":
            raise AppException(400, "CANNOT_DEMOTE_SELF", "不能降低自己的管理员权限")
        summary = await self.repository.get_user_permission_summary(target_user_id)
        if summary is None:
            raise AppException(404, "USER_NOT_FOUND", "目标用户不存在")
        await self.repository.set_user_role(target_user_id, role)
        summary.role = role
        return summary

    # ------------------------------------------------------------------
    # Agent 内部权限过滤（无需数据库查询，直接基于已加载的 summary）
    # ------------------------------------------------------------------

    @staticmethod
    def filter_tables(
        tables: list[TableInfo],
        summary: UserPermissionSummary,
    ) -> list[TableInfo]:
        """过滤 TableInfo 列表，只保留用户有权访问的表。管理员不过滤。"""
        if summary.is_admin:
            return tables
        allowed = set(summary.allowed_table_ids)
        return [t for t in tables if t.id in allowed]

    @staticmethod
    def filter_columns(
        columns: list[ColumnInfo],
        summary: UserPermissionSummary,
    ) -> list[ColumnInfo]:
        """过滤 ColumnInfo 列表，去除被屏蔽的列及不在授权表内的列。管理员不过滤。"""
        if summary.is_admin:
            return columns
        allowed_tables = set(summary.allowed_table_ids)
        denied_columns = set(summary.denied_column_ids)
        return [
            c for c in columns
            if c.table_id in allowed_tables and c.id not in denied_columns
        ]
