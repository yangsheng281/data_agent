"""通用依赖注入提供者。"""

from collections.abc import AsyncIterator

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.mysql_client_manager import mysql_client_manager
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.clients.embedding_client_manager import embedding_client_manager
from app.core.cache import TTLMemoryCache
from app.core.exceptions import AppException
from app.core.rate_limit import RateLimiter
from app.repositories.mysql.conversation_history_mysql_repository import (
    ConversationHistoryMySQLRepository,
)
from app.repositories.mysql.skill_mysql_repository import SkillMySQLRepository
from app.repositories.qdrant.skill_knowledge_qdrant_repository import SkillKnowledgeQdrantRepository
from app.services.conversation_session_service import ConversationSessionService
from app.services.metadata_config_service import MetadataConfigService
from app.services.skill_service import SkillService
from app.services.session_api_service import SessionApiService
from app.services.text2sql_api_service import Text2SQLApiService


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """为 API 请求提供异步 MySQL Session。

    Raises:
        AppException: 数据库连接未初始化时抛出。
    """
    if mysql_client_manager.session_factory is None:
        raise AppException(503, "DATABASE_NOT_READY", "数据库连接尚未初始化")
    async with mysql_client_manager.session_factory() as session:
        yield session


def get_conversation_service(request: Request) -> ConversationSessionService:
    """从应用状态中获取共享的会话服务实例。"""
    return request.app.state.conversation_service


def get_auth_rate_limiter(request: Request) -> RateLimiter:
    """从应用状态中获取认证接口限流器。"""
    return request.app.state.auth_rate_limiter


def get_text2sql_cache(request: Request) -> TTLMemoryCache:
    """从应用状态中获取 Text2SQL 结果缓存。"""
    return request.app.state.text2sql_cache


def get_session_api_service(
    conversation_service: ConversationSessionService = Depends(get_conversation_service),
    session: AsyncSession = Depends(get_db_session),
) -> SessionApiService:
    """构建会话管理服务实例。"""
    return SessionApiService(
        repository=ConversationHistoryMySQLRepository(session),
        conversation_service=conversation_service,
    )


def get_metadata_service(session: AsyncSession = Depends(get_db_session)) -> MetadataConfigService:
    """构建元数据配置服务实例。"""
    return MetadataConfigService(session)


def get_text2sql_service(
    conversation_service: ConversationSessionService = Depends(get_conversation_service),
    cache: TTLMemoryCache = Depends(get_text2sql_cache),
) -> Text2SQLApiService:
    """构建 Text2SQL 服务实例。"""
    return Text2SQLApiService(conversation_service=conversation_service, cache=cache)


def get_skill_service(
    session: AsyncSession = Depends(get_db_session)
) -> SkillService:
    """构造技能知识库服务。"""
    return SkillService(
        skill_mysql_repository=SkillMySQLRepository(session),
        skill_knowledge_qdrant_repository=SkillKnowledgeQdrantRepository(qdrant_client_manager.client),
        embedding_client=embedding_client_manager.client
    )
