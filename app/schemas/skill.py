from typing import List, Optional
from pydantic import BaseModel
from datetime import datetime


class SkillResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[list] = None
    author: Optional[str] = None
    version: Optional[str] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class KnowledgeImportRequest(BaseModel):
    text: str
    source: str = "manual"


class KnowledgeImportResponse(BaseModel):
    status: str
    skill_id: str
    skill_name: str


class SkillKnowledgeResponse(BaseModel):
    id: str
    skill_id: str
    content: str
    metadata: dict
    score: Optional[float] = None
