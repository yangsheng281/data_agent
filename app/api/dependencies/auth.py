"""认证相关依赖注入。"""

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.common import get_db_session
from app.core.exceptions import AppException
from app.core.security import decode_access_token
from app.entities.user import User
from app.repositories.mysql.auth_mysql_repository import AuthMySQLRepository
from app.services.auth_service import AuthService

bearer_scheme = HTTPBearer(auto_error=False)


def get_auth_service(session: AsyncSession = Depends(get_db_session)) -> AuthService:
    """构建认证服务实例。"""
    return AuthService(repository=AuthMySQLRepository(session))


async def get_current_user(
    auth_service: AuthService = Depends(get_auth_service),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> User:
    """从 Bearer Token 解析当前登录用户。

    Raises:
        AppException: 未登录或令牌无效时抛出。
    """
    if credentials is None:
        raise AppException(401, "UNAUTHORIZED", "请先登录")
    payload = decode_access_token(credentials.credentials)
    return await auth_service.get_current_user(str(payload["sub"]))


async def get_current_user_from_query(
    token: str = Query(...),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    """从查询参数 token 中解析当前登录用户（专门用于 SSE）。"""
    if not token:
        raise AppException(401, "UNAUTHORIZED", "请提供认证令牌")
    try:
        payload = decode_access_token(token)
        return await auth_service.get_current_user(str(payload["sub"]))
    except Exception:
        raise AppException(401, "UNAUTHORIZED", "无效的认证令牌")


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """仅允许管理员访问，非管理员返回 403。"""
    if current_user.role != "admin":
        raise AppException(403, "FORBIDDEN", "仅管理员可执行此操作")
    return current_user
