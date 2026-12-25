"""认证相关请求/响应模型定义。"""

from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.schemas.common import BaseSchema


class RegisterRequest(BaseSchema):
    """用户注册请求体。"""

    user_name: str = Field(min_length=2, max_length=32, description="用户名")
    password: str = Field(min_length=8, max_length=32, description="密码")
    confirm_password: str = Field(min_length=8, max_length=32, description="确认密码")

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        has_letter = any(char.isalpha() for char in value)
        has_digit = any(char.isdigit() for char in value)
        if not has_letter or not has_digit:
            raise ValueError("密码必须同时包含字母和数字")
        return value

    @model_validator(mode="after")
    def validate_password_confirmation(self) -> "RegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("两次输入的密码不一致")
        return self


class LoginRequest(BaseSchema):
    """用户登录请求体。"""

    user_name: str = Field(min_length=2, max_length=32, description="用户名")
    password: str = Field(min_length=8, max_length=32, description="密码")


class AccessTokenResponse(BaseSchema):
    """JWT 登录响应体。"""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    user_name: str | None = None
    role: str = "user"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class UserProfileResponse(BaseSchema):
    """当前用户信息响应体。"""

    user_id: str
    user_name: str | None = None
    status: str = "active"
    role: str = "user"
    created_at: datetime
    updated_at: datetime

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"
