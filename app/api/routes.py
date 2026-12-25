"""路由聚合模块。

该模块负责将各业务域 router 统一注册到应用中。
"""

from fastapi import APIRouter

from app.api.routers.auth import router as auth_router
from app.api.routers.export import router as export_router
from app.api.routers.health import router as health_router
from app.api.routers.metadata import router as metadata_router
from app.api.routers.permissions import router as permissions_router
from app.api.routers.sample_import import router as sample_import_router
from app.api.routers.sessions import router as sessions_router
from app.api.routers.skills import router as skills_router
from app.api.routers.text2sql import router as text2sql_router

router = APIRouter()
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(sessions_router)
router.include_router(text2sql_router)
router.include_router(export_router)
router.include_router(sample_import_router)
router.include_router(metadata_router)
router.include_router(skills_router)
router.include_router(permissions_router)
