from datetime import datetime
from sqlalchemy import String, Text, DateTime, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SkillMySQL(Base):
    __tablename__ = "skill"

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="Skill编号"
    )
    name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="Skill名称"
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        comment="Skill描述"
    )
    category: Mapped[str | None] = mapped_column(
        String(64),
        comment="分类"
    )
    tags: Mapped[list | None] = mapped_column(
        JSON,
        comment="标签列表"
    )
    author: Mapped[str | None] = mapped_column(
        String(64),
        comment="作者/维护者"
    )
    version: Mapped[str | None] = mapped_column(
        String(32),
        comment="版本号"
    )
    created_by: Mapped[str | None] = mapped_column(
        String(64),
        comment="创建人业务编号"
    )
    updated_by: Mapped[str | None] = mapped_column(
        String(64),
        comment="更新人业务编号"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.now,
        comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
        comment="更新时间"
    )
