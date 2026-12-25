"""元数据配置相关请求/响应模型定义。"""

from datetime import datetime

from pydantic import Field

from app.schemas.common import BaseSchema


class MetadataColumnDraft(BaseSchema):
    """可视化编辑的字段配置。"""

    name: str = Field(min_length=1, max_length=128)
    role: str = Field(min_length=1, max_length=32)
    description: str = Field(default="", max_length=1000)
    alias: list[str] = Field(default_factory=list)
    sync: bool = Field(default=False)


class MetadataTableDraft(BaseSchema):
    """可视化编辑的表配置。"""

    name: str = Field(min_length=1, max_length=128)
    role: str = Field(min_length=1, max_length=32)
    description: str = Field(default="", max_length=1000)
    columns: list[MetadataColumnDraft] = Field(default_factory=list)


class MetadataMetricDraft(BaseSchema):
    """可视化编辑的指标配置。"""

    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=1000)
    relevant_columns: list[str] = Field(default_factory=list)
    alias: list[str] = Field(default_factory=list)
    sql_examples: list[str] = Field(default_factory=list)


class MetadataDraft(BaseSchema):
    """可视化编辑的完整元数据草稿。"""

    tables: list[MetadataTableDraft] = Field(default_factory=list)
    metrics: list[MetadataMetricDraft] = Field(default_factory=list)


class MetadataPreviewRequest(BaseSchema):
    """根据草稿生成 YAML 预览请求体。"""

    config_name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=255)
    draft: MetadataDraft


class MetadataSaveRequest(MetadataPreviewRequest):
    """保存元数据草稿为配置请求体。"""


class MetadataUpdateRequest(BaseSchema):
    """用草稿更新元数据配置请求体。"""

    config_name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=255)
    draft: MetadataDraft


class MetadataYamlUpdateRequest(BaseSchema):
    """用原始 YAML 更新元数据配置请求体。"""

    config_name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=255)
    content: str = Field(min_length=1)


class MetadataPreviewResponse(BaseSchema):
    """元数据 YAML 预览响应体。"""

    yaml_content: str
    draft: MetadataDraft


class MetadataConfigResponse(BaseSchema):
    """持久化后的元数据配置响应体。"""

    id: int
    config_name: str
    description: str | None = None
    content: str
    draft: MetadataDraft | None = None
    created_by: str | None = None
    updated_by: str | None = None
    created_at: datetime
    updated_at: datetime


class MetadataSyncResponse(BaseSchema):
    """元数据同步响应体。"""

    message: str
    config_id: int


class MetadataUploadResponse(BaseSchema):
    """上传 YAML 后的解析响应体。"""

    file_name: str
    yaml_content: str
    draft: MetadataDraft
