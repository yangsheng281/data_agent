from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Skill:
    id: str
    name: str
    description: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[list] = None
    author: Optional[str] = None
    version: Optional[str] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class SkillKnowledge:
    id: str
    skill_id: str
    content: str
    metadata: dict = field(default_factory=dict)
    score: Optional[float] = None  # 用于检索时的评分
