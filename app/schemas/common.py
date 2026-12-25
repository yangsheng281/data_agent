"""通用的请求/响应模型定义。"""

from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class BaseSchema(BaseModel):
    """统一启用 ORM 模式的基础模型。"""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ApiErrorResponse(BaseSchema):
    """标准错误响应。"""

    code: str = Field(description="错误码")
    message: str = Field(description="错误说明")
    detail: Any | None = Field(default=None, description="错误详情")


class PaginatedResponse(BaseSchema, Generic[T]):
    """分页响应。"""

    items: list[T]
    total: int
    page: int
    page_size: int


class MessageResponse(BaseSchema):
    """简单消息响应。"""

    message: str


class HealthResponse(BaseSchema):
    """健康检查响应。"""

    status: str = "ok"
    timestamp: datetime
