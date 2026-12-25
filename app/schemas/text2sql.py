"""Text2SQL 相关请求/响应模型定义。"""

from typing import Any

from pydantic import Field

from app.schemas.common import BaseSchema


class Text2SQLRequest(BaseSchema):
    """Text2SQL 请求体（同步/流式共用）。"""

    thread_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=4000)
    timeout_seconds: int = Field(default=60, ge=5, le=180)
    use_cache: bool = Field(default=True)
    # 提数落盘路径（可选）：目录或 .csv 文件，空 = 只在线展示
    export_path: str | None = Field(default=None, max_length=260)


class Text2SQLResponse(BaseSchema):
    """Text2SQL 响应体。"""

    turn_number: int
    query: str
    sql: str | None = None
    sql_result: list[dict[str, Any]]
    answer: str
    cached: bool = False
    # sql=数据查询；chat=闲聊直答；clarify=信息不足，本轮反问用户补充
    intent_type: str = "sql"
    need_clarification: bool = False
    # 用户在原问题里给了导出路径时，这里返回真实落盘文件路径
    export_path: str | None = None
