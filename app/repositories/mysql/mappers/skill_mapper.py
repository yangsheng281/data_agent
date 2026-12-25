from app.entities.skill import Skill
from app.models.skill_mysql import SkillMySQL


class SkillMapper:
    @staticmethod
    def to_entity(model: SkillMySQL) -> Skill:
        return Skill(
            id=model.id,
            name=model.name,
            description=model.description,
            category=model.category,
            tags=model.tags,
            author=model.author,
            version=model.version,
            created_by=model.created_by,
            updated_by=model.updated_by,
            created_at=model.created_at,
            updated_at=model.updated_at
        )

    @staticmethod
    def to_model(entity: Skill) -> SkillMySQL:
        model = SkillMySQL(
            id=entity.id,
            name=entity.name,
            description=entity.description,
            category=entity.category,
            tags=entity.tags,
            author=entity.author,
            version=entity.version,
            created_by=entity.created_by,
            updated_by=entity.updated_by
        )
        if entity.created_at:
            model.created_at = entity.created_at
        if entity.updated_at:
            model.updated_at = entity.updated_at
        return model
