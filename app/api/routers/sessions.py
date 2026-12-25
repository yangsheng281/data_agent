"""会话与消息历史路由。

一个"会话"（Session）对应 LangGraph 中的一个 thread（对话线程）。
每个会话维护两部分数据：
1. 短期记忆 — 存在 Redis 中，由 LangGraph Checkpointer 自动管理
2. 长期历史 — 存在 MySQL 中，支持分页查询

会话的隔离规则：
- same user + same thread_id → 同一段连续对话（有上下文记忆）
- same user + different thread_id → 不同对话（互相独立）
- different user + same thread_id → 不同对话（thread_id 前拼接了 user_id，不会串扰）

路由清单：
- POST   /api/sessions                      → 创建新会话
- GET    /api/sessions                      → 分页查询会话列表
- GET    /api/sessions/{thread_id}          → 查询单个会话
- PATCH  /api/sessions/{thread_id}          → 更新会话标题/状态
- DELETE /api/sessions/{thread_id}          → 删除会话 + 清空短期记忆
- GET    /api/sessions/{thread_id}/messages → 分页查询聊天记录
- POST   /api/sessions/{thread_id}/messages → 在会话中发送消息（Text2SQL）
"""

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.common import get_session_api_service, get_text2sql_service
from app.entities.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.message import ConversationTurnResponse, MessageCreateRequest
from app.schemas.session import SessionCreateRequest, SessionResponse, SessionUpdateRequest
from app.schemas.text2sql import Text2SQLResponse
from app.services.session_api_service import SessionApiService
from app.services.text2sql_api_service import Text2SQLApiService

router = APIRouter(tags=["sessions"])


@router.post(
    "/api/sessions",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="创建会话",
)
async def create_session(
    payload: SessionCreateRequest,
    # 所有会话接口都需要登录认证
    current_user: User = Depends(get_current_user),
    service: SessionApiService = Depends(get_session_api_service),
) -> SessionResponse:
    """创建会话。

    请求方式：POST
    路径：/api/sessions
    是否需要登录：是
    请求体：
    {
        "thread_id": "可选，不传则自动生成",
        "session_title": "可选，会话标题"
    }
    响应体：SessionResponse（含 thread_id、状态、时间戳等）
    """
    created = await service.create_session(
        user_id=current_user.user_id,
        session_title=payload.session_title,
        thread_id=payload.thread_id,
    )
    return SessionResponse.model_validate(created)


@router.get(
    "/api/sessions",
    response_model=PaginatedResponse[SessionResponse],
    summary="分页查询会话列表",
)
async def list_sessions(
    # Query() 表示从 URL 查询字符串中获取参数
    # default=1 表示默认第1页，ge=1 表示最小值为1
    page: int = Query(default=1, ge=1),
    # ge=1 表示最小1条/页，le=100 表示最大100条/页
    page_size: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    service: SessionApiService = Depends(get_session_api_service),
) -> PaginatedResponse[SessionResponse]:
    """分页查询当前用户会话列表。

    请求方式：GET
    路径：/api/sessions?page=1&page_size=10
    是否需要登录：是
    响应体：
    {
        "items": [SessionResponse, ...],
        "total": 总记录数,
        "page": 当前页码,
        "page_size": 每页条数
    }

    PaginatedResponse 是一个泛型模型，这里的 [SessionResponse] 表示
    items 数组中的每个元素都是 SessionResponse 类型。
    """
    items, total = await service.list_sessions(current_user.user_id, page, page_size)
    return PaginatedResponse[SessionResponse](
        items=[SessionResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/api/sessions/{thread_id}",
    response_model=SessionResponse,
    summary="查询单个会话",
)
async def get_session(
    # 路径参数，从 URL 中提取，对应路由模式中的 {thread_id}
    thread_id: str,
    current_user: User = Depends(get_current_user),
    service: SessionApiService = Depends(get_session_api_service),
) -> SessionResponse:
    """查询单个会话。

    请求方式：GET
    路径：/api/sessions/{thread_id}
    是否需要登录：是
    """
    item = await service.get_session(current_user.user_id, thread_id)
    return SessionResponse.model_validate(item)


@router.patch(
    "/api/sessions/{thread_id}",
    response_model=SessionResponse,
    summary="更新会话",
)
async def update_session(
    thread_id: str,
    payload: SessionUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: SessionApiService = Depends(get_session_api_service),
) -> SessionResponse:
    """更新会话标题或状态。

    请求方式：PATCH（部分更新，区别于 PUT 的全量替换）
    路径：/api/sessions/{thread_id}
    是否需要登录：是
    请求体（可选字段，只传需要更新的）：
    {
        "session_title": "新标题",
        "session_status": "active / archived"
    }
    """
    updated = await service.update_session(
        user_id=current_user.user_id,
        thread_id=thread_id,
        session_title=payload.session_title,
        session_status=payload.session_status,
    )
    return SessionResponse.model_validate(updated)


@router.delete(
    "/api/sessions/{thread_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除会话",
)
async def delete_session(
    thread_id: str,
    current_user: User = Depends(get_current_user),
    service: SessionApiService = Depends(get_session_api_service),
) -> Response:
    """删除会话并清空其短期记忆。

    请求方式：DELETE
    路径：/api/sessions/{thread_id}
    是否需要登录：是
    响应：204 No Content（没有响应体）

    做了两件事：
    1. 删除 MySQL 中的会话记录和聊天历史
    2. 清空 Redis 中的 LangGraph 短期记忆（通过 reset_thread_memory）
    """
    await service.delete_session(current_user.user_id, thread_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/api/sessions/{thread_id}/messages",
    response_model=PaginatedResponse[ConversationTurnResponse],
    tags=["messages"],
    summary="分页查询聊天记录",
)
async def list_messages(
    thread_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    service: SessionApiService = Depends(get_session_api_service),
) -> PaginatedResponse[ConversationTurnResponse]:
    """分页查询会话内聊天记录（按轮次聚合）。

    请求方式：GET
    路径：/api/sessions/{thread_id}/messages?page=1&page_size=20
    是否需要登录：是
    响应体：
    {
        "items": [{
            "turn_number": 轮次,
            "user_message": "用户问题",
            "assistant_message": "AI 回答",
            "resolved_query": "解析后的查询（消除指代后的完整问题）",
            "generated_sql": "生成的 SQL（可为空）",
            "sql_result": [SQL 查询结果行],
            "created_at": "创建时间"
        }, ...],
        "total": 总轮次数,
        "page": 当前页码,
        "page_size": 每页条数
    }

    每一条代表一轮完整的对话（用户提问 + AI 回答 + SQL + 结果）。
    不包含中间过程（如关键词抽取、向量召回等节点输出）。
    """
    items, total = await service.list_turns(current_user.user_id, thread_id, page, page_size)
    return PaginatedResponse[ConversationTurnResponse](
        items=[ConversationTurnResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/api/sessions/{thread_id}/messages",
    response_model=Text2SQLResponse,
    tags=["messages"],
    summary="新增聊天消息",
)
async def create_message(
    thread_id: str,
    payload: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
    # 注意：这里注入的是 Text2SQLApiService（而非 SessionApiService）
    # 因为这个接口本质上是执行 Text2SQL 查询，用法同 /api/text2sql/query
    service: Text2SQLApiService = Depends(get_text2sql_service),
) -> Text2SQLResponse:
    """在会话内发起同步 Text2SQL 请求。

    请求方式：POST
    路径：/api/sessions/{thread_id}/messages
    是否需要登录：是
    请求体：
    {
        "message": "自然语言问题（1-4000字符）",
        "timeout_seconds": "超时秒数（默认60，范围5-180）",
        "use_cache": "是否使用缓存（默认true）"
    }
    响应体：
    {
        "turn_number": 当前轮次,
        "query": "用户原始问题",
        "sql": "生成的 SQL",
        "sql_result": [查询结果],
        "answer": "AI 自然语言回答",
        "cached": true/false（是否来自缓存）
    }

    这个接口等同于先 POST /api/sessions 创建会话，
    再 POST /api/text2sql/query 执行查询。
    合并一步完成：如果 thread_id 对应的会话不存在则自动创建。
    """
    result = await service.query(
        user_id=current_user.user_id,
        thread_id=thread_id,
        message=payload.message,
        timeout_seconds=payload.timeout_seconds,
        use_cache=payload.use_cache,
        export_path=payload.export_path,
    )
    return Text2SQLResponse.model_validate(result)


@router.post(
    "/api/sessions/{thread_id}/messages/stream",
    tags=["messages"],
    summary="流式新增聊天消息",
)
async def create_message_stream(
    thread_id: str,
    payload: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
    service: Text2SQLApiService = Depends(get_text2sql_service),
) -> StreamingResponse:
    """在会话内发起流式 Text2SQL 请求。

    作用：支持在特定会话 thread_id 下进行流式对话。
    """
    return StreamingResponse(
        service.stream(
            user_id=current_user.user_id,
            thread_id=thread_id,
            message=payload.message,
            timeout_seconds=payload.timeout_seconds,
            export_path=payload.export_path,
        ),
        media_type="text/event-stream",
    )
