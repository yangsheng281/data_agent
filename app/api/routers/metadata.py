"""元数据路由：预览、上传、保存与同步。"""

import asyncio
import json
from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.dependencies.auth import get_current_user_from_query, require_admin
from app.api.dependencies.common import get_metadata_service
from app.entities.user import User
from app.schemas.metadata import (
    MetadataConfigResponse,
    MetadataPreviewRequest,
    MetadataPreviewResponse,
    MetadataSaveRequest,
    MetadataUpdateRequest,
    MetadataUploadResponse,
    MetadataYamlUpdateRequest,
)
from app.services.metadata_config_service import MetadataConfigService

router = APIRouter(tags=["metadata"])


@router.post(
    "/api/metadata/preview",
    response_model=MetadataPreviewResponse,
    summary="预览元数据 YAML",
)
async def preview_metadata(
        payload: MetadataPreviewRequest,
        _: User = Depends(require_admin),
        service: MetadataConfigService = Depends(get_metadata_service),
) -> MetadataPreviewResponse:
    """根据草稿生成 YAML 预览。"""
    yaml_content, draft = await service.preview(payload.draft)
    return MetadataPreviewResponse(yaml_content=yaml_content, draft=draft)


@router.post(
    "/api/metadata/configs",
    response_model=MetadataConfigResponse,
    status_code=status.HTTP_201_CREATED,
    summary="保存元数据配置",
)
async def create_metadata_config(
        payload: MetadataSaveRequest,
        current_user: User = Depends(require_admin),
        service: MetadataConfigService = Depends(get_metadata_service),
) -> MetadataConfigResponse:
    """保存元数据配置。"""
    result = await service.create_config(
        config_name=payload.config_name,
        description=payload.description,
        draft=payload.draft,
        created_by=current_user.user_id,
    )
    return MetadataConfigResponse.model_validate(result)


@router.post(
    "/api/metadata/configs/upload",
    response_model=MetadataUploadResponse,
    summary="上传元数据文件",
)
async def upload_metadata_config(
        file: UploadFile = File(...),
        _: User = Depends(require_admin),
        service: MetadataConfigService = Depends(get_metadata_service),
) -> MetadataUploadResponse:
    """上传 YAML 文件并解析内容。"""
    file_name, draft, yaml_content = await service.upload_preview(
        file.filename,
        await file.read(),
    )
    return MetadataUploadResponse(
        file_name=file_name,
        draft=draft,
        yaml_content=yaml_content,
    )


@router.get("/api/metadata/configs")
async def list_configs(
    page: int = 1,
    page_size: int = 10,
    service: MetadataConfigService = Depends(get_metadata_service),
    _: User = Depends(require_admin),
):
    """查询所有已保存的配置列表（全局共享）。"""
    items, total = await service.list_configs(page=page, page_size=page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/api/metadata/configs/{config_id}")
async def get_config(
    config_id: int,
    service: MetadataConfigService = Depends(get_metadata_service),
    _: User = Depends(require_admin),
):
    """查询单个配置详情。"""
    return await service.get_config(config_id=config_id)


@router.delete("/api/metadata/configs/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_config(
    config_id: int,
    service: MetadataConfigService = Depends(get_metadata_service),
    _: User = Depends(require_admin),
):
    """删除配置。"""
    await service.delete_config(config_id=config_id)


@router.put("/api/metadata/configs/{config_id}")
async def update_config(
    config_id: int,
    payload: MetadataUpdateRequest,
    current_user: User = Depends(require_admin),
    service: MetadataConfigService = Depends(get_metadata_service),
):
    """更新配置。"""
    return await service.update_config(
        config_id=config_id,
        config_name=payload.config_name,
        description=payload.description,
        draft=payload.draft,
        updated_by=current_user.user_id,
    )


@router.post("/api/metadata/configs/{config_id}/sync")
async def sync_config(
    config_id: int,
    service: MetadataConfigService = Depends(get_metadata_service),
    _: User = Depends(require_admin),
):
    """同步配置到知识库。"""
    await service.sync_to_knowledge_base(config_id=config_id)
    return {"status": "success"}


@router.put(
    "/api/metadata/configs/{config_id}/yaml",
    response_model=MetadataConfigResponse,
    summary="用 YAML 更新元数据配置",
)
async def update_metadata_config_yaml(
        config_id: int,
        payload: MetadataYamlUpdateRequest,
        current_user: User = Depends(require_admin),
        service: MetadataConfigService = Depends(get_metadata_service),
) -> MetadataConfigResponse:
    """用原始 YAML 更新元数据配置。"""
    result = await service.update_config_from_yaml(
        config_id=config_id,
        config_name=payload.config_name,
        description=payload.description,
        content=payload.content,
        updated_by=current_user.user_id,
    )
    return MetadataConfigResponse.model_validate(result)


@router.get(
    "/api/metadata/configs/{config_id}/sync/stream",
    summary="流式获取同步进度",
)
async def sync_metadata_config_stream(
        config_id: int,
        _: User = Depends(get_current_user_from_query),
        service: MetadataConfigService = Depends(get_metadata_service),
):
    """通过 SSE (Server-Sent Events) 流式获取元数据同步进度。"""

    async def event_generator():
        yield f"data: {json.dumps({'percent': 0, 'message': '已建立实时同步通道'}, ensure_ascii=False)}\n\n"

        queue: asyncio.Queue = asyncio.Queue()

        async def callback(percent: int, message: str):
            await queue.put({"percent": percent, "message": message})

        sync_task = asyncio.create_task(
            service.sync_to_knowledge_base(config_id=config_id, progress_callback=callback)
        )

        try:
            while not sync_task.done() or not queue.empty():
                try:
                    data = await asyncio.wait_for(queue.get(), timeout=0.5)
                    yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    if sync_task.done() and queue.empty():
                        break
                    continue

            if sync_task.done() and sync_task.exception():
                error_msg = str(sync_task.exception())
                yield f"data: {json.dumps({'percent': -1, 'message': f'同步失败: {error_msg}'}, ensure_ascii=False)}\n\n"
            else:
                yield f"data: {json.dumps({'percent': 100, 'message': '同步流程全部完成'}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'percent': -1, 'message': f'数据流异常: {str(e)}'}, ensure_ascii=False)}\n\n"
        finally:
            if not sync_task.done():
                sync_task.cancel()

    return StreamingResponse(event_generator(), media_type="text/event-stream")
