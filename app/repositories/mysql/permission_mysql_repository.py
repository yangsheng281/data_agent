from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.entities.permission import UserPermissionSummary
from app.entities.user import User


class PermissionMySQLRepository:
    """用户权限相关的 MySQL 仓储。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # 用户列表（供管理员使用）
    # ------------------------------------------------------------------

    async def list_users(self) -> list[User]:
        """查询所有用户（仅基础字段）。"""
        result = await self.session.execute(
            text(
                """
                SELECT id, user_id, user_name, password_hash, status, role,
                       last_login_at, created_at, updated_at
                FROM `user`
                ORDER BY created_at ASC
                """
            )
        )
        rows = result.mappings().all()
        return [User(**row) for row in rows]

    # ------------------------------------------------------------------
    # 权限查询
    # ------------------------------------------------------------------

    async def get_allowed_table_ids(self, user_id: str) -> list[str]:
        """返回指定用户被授权的所有 table_id。"""
        result = await self.session.execute(
            text(
                "SELECT table_id FROM user_table_permission WHERE user_id = :user_id"
            ),
            {"user_id": user_id},
        )
        return [row[0] for row in result.fetchall()]

    async def get_denied_column_ids(self, user_id: str) -> list[str]:
        """返回指定用户被屏蔽的所有 column_id。"""
        result = await self.session.execute(
            text(
                "SELECT column_id FROM user_column_deny WHERE user_id = :user_id"
            ),
            {"user_id": user_id},
        )
        return [row[0] for row in result.fetchall()]

    async def get_user_permission_summary(self, user_id: str) -> UserPermissionSummary | None:
        """查询指定用户的完整权限摘要。"""
        result = await self.session.execute(
            text("SELECT user_id, user_name, role FROM `user` WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        summary = UserPermissionSummary(
            user_id=row["user_id"],
            user_name=row["user_name"],
            role=row["role"],
        )
        summary.allowed_table_ids = await self.get_allowed_table_ids(user_id)
        summary.denied_column_ids = await self.get_denied_column_ids(user_id)
        return summary

    async def list_user_permission_summaries(self) -> list[UserPermissionSummary]:
        """查询所有用户的权限摘要列表。"""
        users = await self.list_users()
        summaries = []
        for user in users:
            table_ids = await self.get_allowed_table_ids(user.user_id)
            column_ids = await self.get_denied_column_ids(user.user_id)
            summaries.append(
                UserPermissionSummary(
                    user_id=user.user_id,
                    user_name=user.user_name,
                    role=user.role,
                    allowed_table_ids=table_ids,
                    denied_column_ids=column_ids,
                )
            )
        return summaries

    # ------------------------------------------------------------------
    # 权限写入（全量替换）
    # ------------------------------------------------------------------

    async def set_table_permissions(self, user_id: str, table_ids: list[str]) -> None:
        """全量替换用户的表权限白名单。"""
        await self.session.execute(
            text("DELETE FROM user_table_permission WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        for table_id in table_ids:
            await self.session.execute(
                text(
                    "INSERT INTO user_table_permission (user_id, table_id) VALUES (:user_id, :table_id)"
                ),
                {"user_id": user_id, "table_id": table_id},
            )
        await self.session.commit()

    async def set_column_denies(self, user_id: str, column_ids: list[str]) -> None:
        """全量替换用户的列屏蔽黑名单。"""
        await self.session.execute(
            text("DELETE FROM user_column_deny WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        for column_id in column_ids:
            await self.session.execute(
                text(
                    "INSERT INTO user_column_deny (user_id, column_id) VALUES (:user_id, :column_id)"
                ),
                {"user_id": user_id, "column_id": column_id},
            )
        await self.session.commit()

    async def set_user_role(self, user_id: str, role: str) -> None:
        """更新用户角色（admin / user）。"""
        await self.session.execute(
            text("UPDATE `user` SET role = :role WHERE user_id = :user_id"),
            {"role": role, "user_id": user_id},
        )
        await self.session.commit()
