"""FastAPI 应用工厂。

该模块是整个 Web 后端的入口点，负责：
1. 初始化 FastAPI 应用实例
2. 注册 CORS 中间件
3. 注册全局异常处理器
4. 注册路由
5. 管理应用生命周期
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import router
from app.core.cache import TTLMemoryCache
from app.core.exceptions import (
    AppException,
    app_exception_handler,
    unexpected_exception_handler,
    validation_exception_handler,
)
from app.core.rate_limit import RateLimiter
from app.services.conversation_session_service import ConversationSessionService


class SPAStaticFiles(StaticFiles):
    """前端单页应用静态托管。

    前端用 BrowserRouter，直接访问 ``/login``、``/chat`` 这类前端路由时服务端
    没有对应文件；这里把未命中的路径统一回退到 ``index.html``，由前端路由接管。
    """

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404:
                return await super().get_response("index.html", scope)
            raise


FRONTEND_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"


def _register_exception_handlers(app: FastAPI) -> None:
    """注册全局异常处理器。

    - AppException           → 业务逻辑异常，手动抛出的已知异常
    - RequestValidationError → Pydantic 参数校验失败
    - Exception              → 兜底处理器，避免原始堆栈泄漏
    """
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unexpected_exception_handler)


def create_app() -> FastAPI:
    """创建 FastAPI 应用实例。

    这是一个工厂函数，每次调用创建一个全新的应用。

    Returns:
        已配置好的 FastAPI 实例，可直接交由 uvicorn 运行。
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """应用生命周期管理器。

        初始化了三个全局状态：
        1. auth_rate_limiter   — 认证接口限流器，防止暴力破解
        2. text2sql_cache      — SQL 查询结果缓存，相同问题短时复用
        3. conversation_service — 核心对话引擎，封装了 LangGraph 图执行器
        """
        app.state.auth_rate_limiter = RateLimiter()
        app.state.text2sql_cache = TTLMemoryCache(default_ttl_seconds=60)
        app.state.conversation_service = ConversationSessionService()

        await app.state.conversation_service.init()

        yield

        await app.state.conversation_service.close()

    app = FastAPI(
        title="NovaSQL",
        description="面向 Text2SQL 场景的智能数据对话平台",
        version="1.0.0",
        openapi_version="3.0.3",
        lifespan=lifespan,
    )

    # 注册 CORS 中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 注册全局异常处理器
    _register_exception_handlers(app)

    # 注册路由
    app.include_router(router)

    # 前端产物存在时，由同一个端口托管（前端 API 走相对路径，天然同源）。
    # 必须放在路由之后注册：Starlette 按注册顺序匹配，API 路由优先于静态兜底。
    if (FRONTEND_DIST / "index.html").is_file():
        app.mount("/", SPAStaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")

    return app
