"""权限管理路由（仅管理员可访问）。

提供表级和字段级访问控制的配置接口：
- GET  /api/permissions/tables                → 列出所有表（含列）
- GET  /api/permissions/users                 → 列出所有用户及其权限摘要
- GET  /api/permissions/users/{user_id}       → 查询指定用户的权限
- PUT  /api/permissions/users/{user_id}       → 全量更新指定用户的权限
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import require_admin
from app.api.dependencies.common import get_db_session
from app.entities.user import User
from app.repositories.mysql.meta_mysql_repository import MetaMySQLRepository
from app.repositories.mysql.permission_mysql_repository import PermissionMySQLRepository
from app.schemas.permission import (
    TableWithColumnsResponse,
    UpdateUserPermissionsRequest,
    UpdateUserRoleRequest,
    UserPermissionSummaryResponse,
)
from app.services.permission_service import PermissionService

router = APIRouter(prefix="/api/permissions", tags=["permissions"])


def get_permission_service(session: AsyncSession = Depends(get_db_session)) -> PermissionService:
    return PermissionService(PermissionMySQLRepository(session))


def get_meta_repository(session: AsyncSession = Depends(get_db_session)) -> MetaMySQLRepository:
    return MetaMySQLRepository(session)


@router.get(
    "/tables",
    response_model=list[TableWithColumnsResponse],
    summary="列出所有表及其字段（管理员）",
)
async def list_tables_with_columns(
    _admin: User = Depends(require_admin),
    meta_repo: MetaMySQLRepository = Depends(get_meta_repository),
) -> list[TableWithColumnsResponse]:
    tables = await meta_repo.list_all_tables()
    result = []
    for table in tables:
        columns = await meta_repo.list_columns_by_table_id(table.id)
        result.append(
            TableWithColumnsResponse(
                id=table.id,
                name=table.name,
                description=table.description,
                columns=[
                    {"id": c.id, "name": c.name, "description": c.description}
                    for c in columns
                ],
            )
        )
    return result


@router.get(
    "/users",
    response_model=list[UserPermissionSummaryResponse],
    summary="列出所有用户权限（管理员）",
)
async def list_user_permissions(
    _admin: User = Depends(require_admin),
    service: PermissionService = Depends(get_permission_service),
) -> list[UserPermissionSummaryResponse]:
    summaries = await service.list_user_permissions()
    return [UserPermissionSummaryResponse.model_validate(s.__dict__) for s in summaries]


@router.get(
    "/users/{user_id}",
    response_model=UserPermissionSummaryResponse,
    summary="查询指定用户权限（管理员）",
)
async def get_user_permissions(
    user_id: str,
    _admin: User = Depends(require_admin),
    service: PermissionService = Depends(get_permission_service),
) -> UserPermissionSummaryResponse:
    summary = await service.get_user_permissions(user_id)
    return UserPermissionSummaryResponse.model_validate(summary.__dict__)


@router.put(
    "/users/{user_id}",
    response_model=UserPermissionSummaryResponse,
    summary="更新指定用户权限（管理员）",
)
async def update_user_permissions(
    user_id: str,
    payload: UpdateUserPermissionsRequest,
    _admin: User = Depends(require_admin),
    service: PermissionService = Depends(get_permission_service),
) -> UserPermissionSummaryResponse:
    summary = await service.update_user_permissions(
        target_user_id=user_id,
        allowed_table_ids=payload.allowed_table_ids,
        denied_column_ids=payload.denied_column_ids,
    )
    return UserPermissionSummaryResponse.model_validate(summary.__dict__)


@router.patch(
    "/users/{user_id}/role",
    response_model=UserPermissionSummaryResponse,
    summary="更新用户角色（管理员）",
)
async def update_user_role(
    user_id: str,
    payload: UpdateUserRoleRequest,
    admin: User = Depends(require_admin),
    service: PermissionService = Depends(get_permission_service),
) -> UserPermissionSummaryResponse:
    summary = await service.update_user_role(
        operator_user_id=admin.user_id,
        target_user_id=user_id,
        role=payload.role,
    )
    return UserPermissionSummaryResponse.model_validate(summary.__dict__)
