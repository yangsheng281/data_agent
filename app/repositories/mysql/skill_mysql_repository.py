from typing import Optional, Sequence
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.entities.skill import Skill
from app.models.skill_mysql import SkillMySQL
from app.repositories.mysql.mappers.skill_mapper import SkillMapper


class SkillMySQLRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def save_skill(self, skill: Skill) -> Skill:
        """保存技能信息（Insert or Update）。"""
        model = SkillMapper.to_model(skill)
        try:
            merged_model = await self.session.merge(model)
            await self.session.flush()
            await self.session.refresh(merged_model)
            await self.session.commit()
            return SkillMapper.to_entity(merged_model)
        except Exception:
            await self.session.rollback()
            raise

    async def get_skill_by_id(self, skill_id: str) -> Optional[Skill]:
        """根据 ID 获取技能。"""
        result = await self.session.get(SkillMySQL, skill_id)
        return SkillMapper.to_entity(result) if result else None

    async def list_skills(self) -> Sequence[Skill]:
        """列出所有技能，按创建时间倒序。"""
        stmt = select(SkillMySQL).order_by(SkillMySQL.created_at.desc())
        result = await self.session.execute(stmt)
        return [SkillMapper.to_entity(row) for row in result.scalars().all()]

    async def get_skill_by_name(self, name: str) -> Optional[Skill]:
        """根据名称获取技能记录（业务唯一性校验）。"""
        stmt = select(SkillMySQL).where(SkillMySQL.name == name)
        result = await self.session.execute(stmt)
        row = result.scalar_one_or_none()
        return SkillMapper.to_entity(row) if row else None

    async def delete_skill(self, skill_id: str):
        """物理删除技能。"""
        stmt = delete(SkillMySQL).where(SkillMySQL.id == skill_id)
        try:
            await self.session.execute(stmt)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def update_skill(
        self,
        skill_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        category: Optional[str] = None,
        tags: Optional[list] = None,
        author: Optional[str] = None,
        version: Optional[str] = None,
        updated_by: Optional[str] = None
    ):
        """更新技能的名称、描述或元数据。skill_id 不存在时抛出 ValueError。"""
        model = await self.session.get(SkillMySQL, skill_id)
        if not model:
            raise ValueError(f"技能不存在: {skill_id}")

        if name is not None: model.name = name
        if description is not None: model.description = description
        if category is not None: model.category = category
        if tags is not None: model.tags = tags
        if author is not None: model.author = author
        if version is not None: model.version = version
        if updated_by is not None: model.updated_by = updated_by

        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
