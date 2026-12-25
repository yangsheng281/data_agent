"""上传样本 CSV 的匹配与查询模型。"""

from typing import Any

from pydantic import Field

from app.schemas.common import BaseSchema


class SampleCandidate(BaseSchema):
    """一个候选表字段。"""

    table_name: str
    column_name: str
    confidence: float
    reason: str


class SampleColumnMatch(BaseSchema):
    """CSV 某一列的候选匹配。"""

    csv_column: str
    candidates: list[SampleCandidate]


class SampleMatchResponse(BaseSchema):
    upload_id: str
    columns: list[str]
    row_count: int
    truncated: bool = False
    preview_rows: list[dict[str, str]]
    matches: list[SampleColumnMatch]


class SampleMapping(BaseSchema):
    """用户确认后的映射：CSV 列 → 表字段。"""

    csv_column: str = Field(min_length=1, max_length=200)
    table_name: str = Field(min_length=1, max_length=255)
    column_name: str = Field(min_length=1, max_length=255)


class SampleQueryRequest(BaseSchema):
    upload_id: str = Field(min_length=8, max_length=64)
    mappings: list[SampleMapping] = Field(min_length=1, max_length=20)
    export_path: str | None = Field(default=None, max_length=260)
    limit: int = Field(default=500, ge=1, le=5000)


class SampleQueryResponse(BaseSchema):
    sql: str
    matched_table: str
    row_count: int
    rows: list[dict[str, Any]]
    export_path: str | None = None


class SampleExtractRequest(BaseSchema):
    """上传样本 + 自然语言需求 → 建表关联提数。"""

    upload_id: str = Field(min_length=8, max_length=64)
    requirement: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = Field(default=None, max_length=64)
    export_path: str | None = Field(default=None, max_length=260)
    hints: list[SampleMapping] = Field(default_factory=list, max_length=20)


class SampleExtractResponse(BaseSchema):
    turn_number: int | None = None
    query: str
    sql: str
    row_count: int
    rows: list[dict[str, Any]]
    answer: str
    sample_table: str
    export_path: str | None = None
    need_clarification: bool = False
