"""认证与授权相关的安全工具。

该模块提供：
- bcrypt 密码哈希与校验
- JWT 访问令牌签发与解析
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.core.exceptions import AppException

SECRET_KEY = os.getenv("DATA_AGENT_JWT_SECRET", "data-agent-dev-secret-key-32-chars-long!!!")
ALGORITHM = os.getenv("DATA_AGENT_JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("DATA_AGENT_ACCESS_TOKEN_EXPIRE_MINUTES", "120")
)


def hash_password(password: str) -> str:
    """使用 bcrypt 对用户密码做不可逆哈希。

    Args:
        password: 明文密码。

    Returns:
        bcrypt 哈希字符串（UTF-8）。
    """
    password_bytes = password.encode("utf-8")
    hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    """校验明文密码是否与 bcrypt 哈希匹配。

    Args:
        password: 明文密码。
        password_hash: 数据库中保存的 bcrypt 哈希。

    Returns:
        匹配返回 True，否则返回 False。
    """
    if not password_hash:
        return False
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(subject: str, extra_claims: dict[str, Any] | None = None) -> str:
    """签发 JWT 访问令牌。

    Args:
        subject: 令牌主体，通常为业务 user_id。
        extra_claims: 可选额外 claims。

    Returns:
        JWT 字符串。
    """
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {"sub": subject, "iat": now, "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)}
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """解析并校验 JWT 访问令牌。

    Args:
        token: JWT 字符串。

    Returns:
        解析后的 payload。

    Raises:
        AppException: 令牌无效或过期时抛出。
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise AppException(401, "TOKEN_EXPIRED", "登录态已过期，请重新登录") from exc
    except jwt.PyJWTError as exc:
        raise AppException(401, "INVALID_TOKEN", "无效的访问令牌") from exc

    subject = str(payload.get("sub", "")).strip()
    if not subject:
        raise AppException(401, "INVALID_TOKEN", "访问令牌缺少主体信息")
    return payload
