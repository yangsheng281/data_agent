"""查询结果导出路由。

POST /api/export/csv
    按 thread_id + turn_number 从会话历史里取该轮 SQL 结果，
    先落盘到本地目录（local 模式默认 E 盘），再以附件形式返回同一份 CSV。
    落盘路径放在 ``X-Export-Path`` 响应头里（percent-encoded），前端据此提示用户。

这样一次请求同时满足“保存到本地”和“浏览器下载”两个需求，也不需要额外的
文件下载接口与路径穿越校验。
"""

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.common import get_db_session
from app.core.exceptions import AppException
from app.entities.user import User
from app.repositories.mysql.conversation_history_mysql_repository import (
    ConversationHistoryMySQLRepository,
)
from app.schemas.export import ExportCsvRequest
from app.services.export_service import save_csv

router = APIRouter(prefix="/api/export", tags=["export"])

EXPOSED_HEADERS = "Content-Disposition, X-Export-Path, X-Export-File, X-Export-Rows, X-Export-Fallback"


@router.post(
    "/csv",
    summary="导出某一轮查询结果为本地 CSV",
    response_class=Response,
)
async def export_turn_csv(
    payload: ExportCsvRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    """把指定轮次的查询结果写成 CSV 并返回文件流。

    请求体：
    {
        "thread_id": "会话ID",
        "turn_number": 3
    }
    响应：text/csv 附件；响应头 X-Export-Path 为落盘的绝对路径（URL 编码）。
    """
    repository = ConversationHistoryMySQLRepository(session)
    try:
        turns = await repository.list_turns(current_user.user_id, payload.thread_id)
    except ValueError as exc:
        raise AppException(
            404, "SESSION_NOT_FOUND", f"会话不存在：{payload.thread_id}"
        ) from exc

    turn = next((item for item in turns if item.turn_number == payload.turn_number), None)
    if turn is None:
        raise AppException(
            404, "TURN_NOT_FOUND", f"第 {payload.turn_number} 轮对话不存在"
        )
    rows = turn.sql_result or []
    if not rows:
        raise AppException(
            400, "EXPORT_EMPTY", "该轮没有可导出的查询结果（可能未生成 SQL 或结果为空）"
        )

    result = save_csv(rows, f"novasql_t{payload.turn_number}")
    try:
        content = Path(result.saved_path).read_bytes()
    except OSError as exc:
        raise AppException(
            500, "EXPORT_READ_FAILED", f"读取导出文件失败：{exc}"
        ) from exc

    return Response(
        content=content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{result.file_name}"',
            "X-Export-Path": quote(result.saved_path, safe=""),
            "X-Export-File": result.file_name,
            "X-Export-Rows": str(result.row_count),
            "X-Export-Fallback": "1" if result.fallback else "0",
            "Access-Control-Expose-Headers": EXPOSED_HEADERS,
        },
    )
