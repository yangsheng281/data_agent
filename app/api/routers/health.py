"""健康检查路由。

提供一个简单的 GET 接口，供负载均衡器或监控系统检测服务是否存活。
不依赖任何数据库或外部服务，只要应用进程在运行就返回 200。
"""

from datetime import datetime, timezone

from fastapi import APIRouter

from app.schemas.common import HealthResponse


router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthResponse, summary="健康检查")
async def health_check() -> HealthResponse:
    """返回基础健康状态。

    请求方式：GET
    路径：/api/health
    是否需要登录：否
    响应体：{"status": "ok", "timestamp": "2026-06-02T12:00:00Z"}

    这个接口不做任何数据库或外部服务的连通性检测，
    只验证 FastAPI 应用本身是否在运行。
    """
    return HealthResponse(timestamp=datetime.now(timezone.utc))
