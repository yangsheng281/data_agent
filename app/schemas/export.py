"""查询结果导出请求模型。"""

from pydantic import Field

from app.schemas.common import BaseSchema


class ExportCsvRequest(BaseSchema):
    """按“会话 + 轮次”导出该轮 SQL 结果。"""

    thread_id: str = Field(min_length=1, max_length=64)
    turn_number: int = Field(ge=1, description="对话轮次序号（从 1 开始）")
