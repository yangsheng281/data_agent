"""认证路由：注册、登录与个人信息。

负责用户身份认证的三个接口：
1. 注册 — 创建新用户并返回 JWT
2. 登录 — 验证密码并返回 JWT
3. 当前用户 — 根据 JWT 查询用户信息

认证方式：JWT（JSON Web Token）。
登录/注册成功后返回 access_token，前端在后续请求中放入 Authorization 请求头：
    Authorization: Bearer <access_token>

安全措施：
- 注册接口限流：每 IP + 用户名 5 次/5分钟
- 登录接口限流：每 IP + 用户名 10 次/5分钟
- 密码使用 bcrypt 哈希存储（12 轮加密）
- JWT 过期时间默认 120 分钟，由环境变量 DATA_AGENT_ACCESS_TOKEN_EXPIRE_MINUTES 控制
"""

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies.auth import get_auth_service, get_current_user
from app.api.dependencies.common import get_auth_rate_limiter
from app.core.rate_limit import RateLimiter
from app.entities.user import User
from app.schemas.auth import AccessTokenResponse, LoginRequest, RegisterRequest, UserProfileResponse
from app.services.auth_service import AuthService

router = APIRouter(tags=["auth"])


@router.post(
    "/api/auth/register",
    response_model=AccessTokenResponse,
    status_code=status.HTTP_201_CREATED,  # 成功创建返回 201，而非 200
    summary="用户注册",
)
async def register(
        payload: RegisterRequest,
        request: Request,
        auth_service: AuthService = Depends(get_auth_service),
        rate_limiter: RateLimiter = Depends(get_auth_rate_limiter),
) -> AccessTokenResponse:
    """注册用户并返回 JWT。

    请求方式：POST
    路径：/api/auth/register
    是否需要登录：否
    请求体：
    {
        "user_name": "string (2-32字符)",
        "password": "string (8-32字符，必须含字母和数字)",
        "confirm_password": "string (必须与 password 一致)"
    }
    响应体：
    {
        "access_token": "JWT 字符串",
        "token_type": "bearer",
        "expires_in": 7200,
        "user_id": "用户唯一标识",
        "user_name": "用户名"
    }
    """
    # 获取客户端 IP，用于限流键
    client_host = request.client.host if request.client else "unknown"
    # 限流检查：同一 IP + 同一用户名，5分钟内最多注册5次
    # 超出则抛出 AppException(429, "RATE_LIMITED", "请求过于频繁，请稍后重试")
    rate_limiter.check(f"register:{client_host}:{payload.user_name}", 5, 300)
    return await auth_service.register(payload)


@router.post(
    "/api/auth/login",
    response_model=AccessTokenResponse,
    summary="用户登录",
)
async def login(
        payload: LoginRequest,
        request: Request,
        auth_service: AuthService = Depends(get_auth_service),
        rate_limiter: RateLimiter = Depends(get_auth_rate_limiter),
) -> AccessTokenResponse:
    """用户名密码登录并返回 JWT。

    请求方式：POST
    路径：/api/auth/login
    是否需要登录：否
    请求体：
    {
        "user_name": "string",
        "password": "string"
    }
    响应体：同注册接口返回的 AccessTokenResponse
    """
    client_host = request.client.host if request.client else "unknown"
    # 限流：同一 IP + 同一用户名，5分钟内最多登录10次
    rate_limiter.check(f"login:{client_host}:{payload.user_name}", 10, 300)
    return await auth_service.login(payload)


@router.get(
    "/api/auth/me",
    response_model=UserProfileResponse,
    summary="当前用户信息",
)
async def get_profile(
        current_user: User = Depends(get_current_user),
) -> UserProfileResponse:
    """返回当前登录用户信息。

    请求方式：GET
    路径：/api/auth/me
    是否需要登录：是（需要 Authorization: Bearer <token>）
    响应体：
    {
        "user_id": "用户ID",
        "user_name": "用户名",
        "status": "active / disabled",
        "created_at": "创建时间",
        "updated_at": "更新时间"
    }
    """
    # model_validate 是 Pydantic v2 的方法，将 ORM/实体对象转为响应模型
    return UserProfileResponse.model_validate(current_user)
