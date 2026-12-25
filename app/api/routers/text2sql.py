"""Text2SQL 路由：同步与流式接口。

提供两个核心 Text2SQL 接口：
1. 同步接口（/api/text2sql/query）：
   - 收到请求后执行整个 Text2SQL 流水线
   - 等待所有节点执行完毕（包括 SQL 执行），一次性返回完整结果
   - 适合前端需要一次性拿到全部结果的场景

2. 流式接口（/api/text2sql/stream）：
   - 同样执行 Text2SQL 流水线
   - 但逐个事件推送给前端（通过 SSE 协议）
   - 每个事件包含流水线中某个节点的输出
   - 适合前端需要实时展示中间过程的场景（如"正在解析...","正在执行SQL..."）

SSE（Server-Sent Events）协议说明：
- 与 WebSocket 不同，SSE 是单向的（服务器→客户端）
- 基于 HTTP 长连接，浏览器原生支持 EventSource API
- 数据格式：
    event: 事件类型
    data: JSON 数据
    
"""
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.common import get_text2sql_service
from app.entities.user import User
from app.schemas.text2sql import Text2SQLRequest, Text2SQLResponse
from app.services.text2sql_api_service import Text2SQLApiService

router = APIRouter(tags=["text2sql"])


@router.post(
    "/api/text2sql/query",
    response_model=Text2SQLResponse,
    summary="同步执行 Text2SQL",
)
async def execute_text2sql(
    payload: Text2SQLRequest,
    current_user: User = Depends(get_current_user),
    service: Text2SQLApiService = Depends(get_text2sql_service),
) -> Text2SQLResponse:
    """同步执行 Text2SQL 并返回最终结果。

    请求方式：POST
    路径：/api/text2sql/query
    是否需要登录：是
    请求体：
    {
        "thread_id": "会话ID（用于维持上下文）",
        "message": "自然语言问题",
        "timeout_seconds": 60,
        "use_cache": true
    }
    响应体：
    {
        "turn_number": 对话轮次序号,
        "query": "用户原始问题",
        "sql": "生成的 SQL 语句（缓存命中时可能为 null）",
        "sql_result": [{"列名": 值}, ...],
        "answer": "AI 对结果的自然语言解释",
        "cached": true/false
    }

    执行全流程：
    1. 构造缓存键（user_id + thread_id + message 的 SHA256）
    2. 如果 use_cache=true 且缓存命中，直接返回缓存结果
    3. 否则调用 ConversationSessionService.chat() 执行 LangGraph 流水线
    4. 遍历流水线输出事件，直到收到 type="final" 事件
    5. 将最终结果写入缓存，返回给前端
    6. 如果超时（默认60秒）仍未收到 final 事件，抛 504 异常
    """
    result = await service.query(
        user_id=current_user.user_id,
        thread_id=payload.thread_id,
        message=payload.message,
        timeout_seconds=payload.timeout_seconds,
        use_cache=payload.use_cache,
        export_path=payload.export_path,
    )
    return Text2SQLResponse.model_validate(result)


@router.post(
    "/api/text2sql/stream",
    summary="流式执行 Text2SQL",
)
async def stream_text2sql(
    payload: Text2SQLRequest,
    current_user: User = Depends(get_current_user),
    service: Text2SQLApiService = Depends(get_text2sql_service),
) -> StreamingResponse:
    """按 SSE 协议流式输出 Text2SQL 事件。

    请求方式：POST
    路径：/api/text2sql/stream
    是否需要登录：是
    请求体：同同步接口
    响应：SSE 事件流（Content-Type: text/event-stream）

    事件类型（由 LangGraph astream 的 stream_mode="custom" 产出）：
    - "thinking": LLM 正在思考/生成的中间片段
    - "tool_call": 调用了某个检索工具
    - "sql_generated": SQL 已生成
    - "sql_executing": 正在执行 SQL
    - "sql_result": SQL 执行结果
    - "final": 最终结果（包含 turn_number, query, sql, result, answer）
    - "error": 流水线执行出错

    每个事件的格式：
    event: thinking
    data: {"type":"thinking","data":"正在分析查询意图..."}

    前端使用方式（JavaScript）：
    const eventSource = new EventSource('/api/text2sql/stream');
    eventSource.addEventListener('final', (e) => {
        const data = JSON.parse(e.data);
        console.log(data);
    });
    """
    stream = service.stream(
        user_id=current_user.user_id,
        thread_id=payload.thread_id,
        message=payload.message,
        timeout_seconds=payload.timeout_seconds,
        export_path=payload.export_path,
    )
    # StreamingResponse 是 FastAPI 的流式响应包装器
    # 接收一个异步生成器（async generator），逐块推送给客户端
    # media_type="text/event-stream" 是 SSE 协议的标准 Content-Type
    return StreamingResponse(stream, media_type="text/event-stream")
