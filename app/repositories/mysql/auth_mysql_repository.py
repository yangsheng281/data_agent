import uuid
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.entities.user import User


class AuthMySQLRepository:
    """用户认证相关的 MySQL 仓储。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_user_by_user_name(self, user_name: str) -> User | None:
        """根据用户名查询用户。"""
        result = await self.session.execute(
            text(
                """
                SELECT id, user_id, user_name, password_hash, status, role,
                       last_login_at, created_at, updated_at
                FROM `user`
                WHERE user_name = :user_name
                """
            ),
            {"user_name": user_name},
        )
        row = result.mappings().first()
        return User(**row) if row else None

    async def get_user_by_user_id(self, user_id: str) -> User | None:
        """根据业务用户编号查询用户。"""
        result = await self.session.execute(
            text(
                """
                SELECT id, user_id, user_name, password_hash, status, role,
                       last_login_at, created_at, updated_at
                FROM `user`
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user_id},
        )
        row = result.mappings().first()
        return User(**row) if row else None

    async def count_users(self) -> int:
        """返回当前用户总数（用于判断是否为首个注册用户）。"""
        result = await self.session.execute(text("SELECT COUNT(*) FROM `user`"))
        return result.scalar() or 0

    async def create_user(self, user_name: str, password_hash: str, role: str = "user") -> User:
        """创建注册用户。"""
        user_id = uuid.uuid4().hex
        await self.session.execute(
            text(
                """
                INSERT INTO `user` (user_id, user_name, password_hash, status, role)
                VALUES (:user_id, :user_name, :password_hash, 'active', :role)
                """
            ),
            {
                "user_id": user_id,
                "user_name": user_name,
                "password_hash": password_hash,
                "role": role,
            },
        )
        await self.session.commit()
        user = await self.get_user_by_user_id(user_id)
        if user is None:
            raise RuntimeError("用户创建失败")
        return user

    async def update_last_login(self, user_id: str) -> None:
        """更新最近登录时间。"""
        await self.session.execute(
            text(
                """
                UPDATE `user`
                SET last_login_at = :last_login_at,
                    updated_at = CURRENT_TIMESTAMP(3)
                WHERE user_id = :user_id
                """
            ),
            {
                "user_id": user_id,
                "last_login_at": datetime.now(timezone.utc).replace(tzinfo=None),
            },
        )
        await self.session.commit()
