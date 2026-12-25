from fastapi import APIRouter, Depends, HTTPException, status
from app.api.dependencies.auth import require_admin
from app.api.dependencies.common import get_skill_service
from app.entities.user import User
from app.schemas.skill import SkillResponse, KnowledgeImportRequest, SkillKnowledgeResponse, KnowledgeImportResponse
from app.services.skill_service import SkillService

router = APIRouter(prefix="/api/skills", tags=["skills"])


@router.post("/upload", response_model=KnowledgeImportResponse, status_code=status.HTTP_200_OK)
async def upload_skill_file(
    payload: KnowledgeImportRequest,
    current_user: User = Depends(require_admin),
    service: SkillService = Depends(get_skill_service)
):
    """通过上传 Markdown 文件直接创建或更新技能（仅管理员）。"""
    try:
        skill_id = await service.import_knowledge(None, payload.text, payload.source, current_user.user_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    skill = await service.get_skill_by_id(skill_id)
    return {
        "status": "success",
        "skill_id": skill_id,
        "skill_name": skill.name if skill else "Unknown"
    }


@router.get("", response_model=list[SkillResponse])
async def list_skills(
    _: User = Depends(require_admin),
    service: SkillService = Depends(get_skill_service)
):
    """获取所有技能知识库列表（仅管理员）。"""
    return await service.list_skills()


@router.get("/{skill_id}/knowledge", response_model=list[SkillKnowledgeResponse])
async def list_knowledge(
    skill_id: str,
    _: User = Depends(require_admin),
    service: SkillService = Depends(get_skill_service)
):
    """获取指定技能下的所有知识分片（仅管理员）。"""
    return await service.list_knowledge(skill_id)


@router.post("/{skill_id}/knowledge", response_model=dict[str, str])
async def import_knowledge(
    skill_id: str,
    payload: KnowledgeImportRequest,
    current_user: User = Depends(require_admin),
    service: SkillService = Depends(get_skill_service)
):
    """为特定技能导入知识文本（仅管理员）。"""
    try:
        await service.import_knowledge(skill_id, payload.text, payload.source, current_user.user_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return {"status": "success"}


@router.delete("/{skill_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_skill(
    skill_id: str,
    _: User = Depends(require_admin),
    service: SkillService = Depends(get_skill_service)
):
    """删除指定的技能知识库及其关联数据（仅管理员）。"""
    await service.delete_skill(skill_id)
