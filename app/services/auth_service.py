from app.core.exceptions import AppException
from app.core.security import ACCESS_TOKEN_EXPIRE_MINUTES, create_access_token, hash_password, verify_password
from app.entities.user import User
from app.repositories.mysql.auth_mysql_repository import AuthMySQLRepository
from app.schemas.auth import AccessTokenResponse, LoginRequest, RegisterRequest


class AuthService:
    """注册、登录与用户信息服务。"""

    def __init__(
        self,
        repository: AuthMySQLRepository,
    ) -> None:
        self.repository = repository

    async def register(self, request: RegisterRequest) -> AccessTokenResponse:
        """注册用户并签发令牌。首个注册用户自动成为管理员。"""
        existed_user = await self.repository.get_user_by_user_name(request.user_name)
        if existed_user is not None:
            raise AppException(409, "USER_NAME_ALREADY_REGISTERED", "该用户名已存在")
        user_count = await self.repository.count_users()
        role = "admin" if user_count == 0 else "user"
        user = await self.repository.create_user(
            user_name=request.user_name,
            password_hash=hash_password(request.password),
            role=role,
        )
        token = create_access_token(user.user_id)
        return AccessTokenResponse(
            access_token=token,
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user_id=user.user_id,
            user_name=user.user_name,
            role=user.role,
        )

    async def login(self, request: LoginRequest) -> AccessTokenResponse:
        """用户名密码登录。"""
        user = await self.repository.get_user_by_user_name(request.user_name)
        if user is None or not verify_password(request.password, user.password_hash):
            raise AppException(401, "INVALID_CREDENTIALS", "账号或密码错误")
        if user.status != "active":
            raise AppException(403, "USER_DISABLED", "当前账号不可用")
        await self.repository.update_last_login(user.user_id)
        token = create_access_token(user.user_id)
        return AccessTokenResponse(
            access_token=token,
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user_id=user.user_id,
            user_name=user.user_name,
            role=user.role,
        )

    async def get_current_user(self, user_id: str) -> User:
        """查询当前登录用户。"""
        user = await self.repository.get_user_by_user_id(user_id)
        if user is None:
            raise AppException(401, "USER_NOT_FOUND", "用户不存在")
        if user.status != "active":
            raise AppException(403, "USER_DISABLED", "当前账号不可用")
        return user
