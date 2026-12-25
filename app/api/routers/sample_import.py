"""上传样本 CSV 的匹配与提数接口。

POST /api/import/sample/match
    上传 CSV（multipart），返回表头、预览行与每个列匹配到的候选表字段。

POST /api/import/sample/query
    用用户确认后的映射执行过滤查询，可选把结果写入指定路径。
"""

import re

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.common import get_conversation_service, get_db_session
from app.clients.warehouse_client_manager import warehouse_client_manager
from app.core.exceptions import AppException
from app.entities.user import User
from app.entities.permission import UserPermissionSummary
from app.repositories.mysql.meta_mysql_repository import MetaMySQLRepository
from app.repositories.mysql.permission_mysql_repository import PermissionMySQLRepository
from app.repositories.mysql.conversation_history_mysql_repository import (
    ConversationHistoryMySQLRepository,
)
from app.repositories.warehouse.dw_repository import DWRepository
from app.schemas.sample_import import (
    SampleCandidate,
    SampleColumnMatch,
    SampleExtractRequest,
    SampleExtractResponse,
    SampleMatchResponse,
    SampleQueryRequest,
    SampleQueryResponse,
)
from app.services.sample_import_service import (
    MAX_UPLOAD_BYTES,
    build_and_run_extract,
    build_extract_answer,
    build_and_run_query,
    ensure_sample_table,
    export_rows,
    load_upload,
    match_columns,
    parse_csv_bytes,
    requirement_needs_sample,
    save_upload,
)
from app.services.conversation_session_service import (
    ConversationSessionService,
    SessionIdentity,
)

router = APIRouter(prefix="/api/import", tags=["sample-import"])


def _allowed_table_ids(summary: UserPermissionSummary | None) -> set[str] | None:
    if summary is None or summary.is_admin:
        return None
    return set(summary.allowed_table_ids)


_OPTION_RE = re.compile(r"^\s*(\d+)\)\s*(.+?)[；;]\s*$", re.MULTILINE)


async def _resolve_clarify_choice(
    requirement: str,
    thread_id: str | None,
    user_id: str,
    history_repository: ConversationHistoryMySQLRepository,
) -> str:
    """用户只回“1/2/3”时，把它拼回上一条反问里对应的方案。"""
    text = (requirement or "").strip()
    if not thread_id or not re.fullmatch(r"[1-9]", text):
        return requirement
    turns = await history_repository.list_turns(user_id, thread_id)
    if not turns:
        return requirement
    last = turns[-1]
    assistant_message = last.assistant_message or ""
    if "可选方案：" not in assistant_message:
        return requirement
    options = dict(_OPTION_RE.findall(assistant_message))
    chosen = (options.get(text) or "").strip()
    if not chosen:
        return requirement
    return f"{last.user_message}\n\n【用户选择的关联方案】{chosen}"


@router.post(
    "/sample/match",
    response_model=SampleMatchResponse,
    summary="上传样本 CSV 并匹配表字段",
)
async def match_sample(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> SampleMatchResponse:
    """上传 CSV，返回列匹配候选。

    表单字段：``file``（UTF-8 / GBK 均可，最大 6MB）。
    返回的 ``upload_id`` 用于后续 ``/sample/query``。
    """
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise AppException(
            413, "SAMPLE_TOO_LARGE", f"CSV 超过大小上限（{MAX_UPLOAD_BYTES // 1024 // 1024}MB）"
        )
    sample = parse_csv_bytes(raw)
    upload_id = save_upload(raw)

    meta_repository = MetaMySQLRepository(session)
    tables = await meta_repository.list_all_tables()
    columns = await meta_repository.list_all_columns()
    summary = await PermissionMySQLRepository(session).get_user_permission_summary(
        current_user.user_id
    )
    matches = await match_columns(
        sample, columns, tables, _allowed_table_ids(summary)
    )

    return SampleMatchResponse(
        upload_id=upload_id,
        columns=sample.columns,
        row_count=len(sample.rows),
        truncated=sample.truncated,
        preview_rows=sample.rows[:10],
        matches=[
            SampleColumnMatch(
                csv_column=match.csv_column,
                candidates=[
                    SampleCandidate(
                        table_name=candidate.table_name,
                        column_name=candidate.column_name,
                        confidence=candidate.confidence,
                        reason=candidate.reason,
                    )
                    for candidate in match.candidates
                ],
            )
            for match in matches
        ],
    )


@router.post(
    "/sample/query",
    response_model=SampleQueryResponse,
    summary="按样本值匹配提数",
)
async def query_sample(
    payload: SampleQueryRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> SampleQueryResponse:
    """用样本值过滤目标表，返回匹配结果（可选写出 CSV）。"""
    sample = load_upload(payload.upload_id)

    table_names = {mapping.table_name for mapping in payload.mappings}
    if len(table_names) > 1:
        raise AppException(
            400, "SAMPLE_MULTI_TABLE", "目前一次只支持同一张表上的字段过滤"
        )
    table_name = next(iter(table_names))

    meta_repository = MetaMySQLRepository(session)
    tables = await meta_repository.list_all_tables()
    table = next((item for item in tables if item.name == table_name), None)
    if table is None:
        raise AppException(
            400, "SAMPLE_TABLE_UNKNOWN", f"表 {table_name} 不在元数据中"
        )

    permission_repository = PermissionMySQLRepository(session)
    summary = await permission_repository.get_user_permission_summary(current_user.user_id)
    if summary is not None and not summary.is_admin:
        if table.id not in set(summary.allowed_table_ids):
            raise AppException(
                403, "SAMPLE_TABLE_FORBIDDEN", f"没有表 {table_name} 的查询权限"
            )

    table_columns = await meta_repository.list_columns_by_table_id(table.id)
    denied_ids = set(await permission_repository.get_denied_column_ids(current_user.user_id))
    denied_names = {column.name for column in table_columns if column.id in denied_ids}
    for mapping in payload.mappings:
        if mapping.column_name in denied_names:
            raise AppException(
                403, "SAMPLE_COLUMN_FORBIDDEN", f"字段 {mapping.column_name} 已被管理员屏蔽"
            )

    if warehouse_client_manager.engine is None:
        raise AppException(503, "DATABASE_NOT_READY", "数仓连接尚未初始化")
    dw_repository = DWRepository(
        warehouse_client_manager.engine, warehouse_client_manager.config
    )

    select_columns = [
        column.name for column in table_columns if column.id not in denied_ids
    ]
    sql, rows = await build_and_run_query(
        sample=sample,
        table_name=table_name,
        mappings=[(m.csv_column, m.column_name) for m in payload.mappings],
        table_columns=table_columns,
        select_columns=select_columns,
        dw_repository=dw_repository,
        limit=payload.limit,
    )
    export_path = export_rows(rows, payload.export_path)
    return SampleQueryResponse(
        sql=sql,
        matched_table=table_name,
        row_count=len(rows),
        rows=rows,
        export_path=export_path,
    )


@router.post(
    "/sample/extract",
    response_model=SampleExtractResponse,
    summary="按需求提取样本关联数据",
)
async def extract_sample(
    payload: SampleExtractRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    conversation_service: ConversationSessionService = Depends(get_conversation_service),
) -> SampleExtractResponse:
    """把样本建成数仓表，再按自然语言需求关联/加工后提取数据。

    请求体：
    {
        "upload_id": "上传返回的样本编号",
        "requirement": "用样本中的 swift_number 关联 apicode_xxx 表的 swift_number，提取关联后的数据",
        "thread_id": "可选，写入会话历史",
        "export_path": "可选，写到 E:\\\\提数\\\\xxx.csv",
        "hints": [{"csv_column": "swift_number", "table_name": "...", "column_name": "..."}]
    }
    """
    sample = load_upload(payload.upload_id)

    meta_repository = MetaMySQLRepository(session)
    permission_repository = PermissionMySQLRepository(session)
    tables = await meta_repository.list_all_tables()
    all_columns = await meta_repository.list_all_columns()

    summary = await permission_repository.get_user_permission_summary(
        current_user.user_id
    )
    allowed_table_ids = _allowed_table_ids(summary)
    if allowed_table_ids is not None:
        tables = [table for table in tables if table.id in allowed_table_ids]
    permitted_ids = {table.id for table in tables}
    denied_ids = set(await permission_repository.get_denied_column_ids(current_user.user_id))
    visible_columns = [
        column
        for column in all_columns
        if column.table_id in permitted_ids and column.id not in denied_ids
    ]

    if warehouse_client_manager.engine is None:
        raise AppException(503, "DATABASE_NOT_READY", "数仓连接尚未初始化")
    dw_repository = DWRepository(
        warehouse_client_manager.engine, warehouse_client_manager.config
    )

    requirement = payload.requirement
    if payload.thread_id:
        requirement = await _resolve_clarify_choice(
            requirement,
            payload.thread_id,
            current_user.user_id,
            ConversationHistoryMySQLRepository(session),
        )

    sample_table = await ensure_sample_table(
        sample, payload.upload_id, dw_repository
    )

    # 页面挂着样本时，前端会把所有提问都发到这里；如果这句话根本没提样本，
    # 就走普通 Text2SQL，别把“看流水表 10 条”强行改成和样本 JOIN。
    if payload.thread_id and not requirement_needs_sample(
        requirement, sample_table, tables, has_hints=bool(payload.hints)
    ):
        identity = SessionIdentity(
            user_id=current_user.user_id, thread_id=payload.thread_id
        )
        final_payload: dict | None = None
        async for chunk in conversation_service.chat(
            identity, requirement, export_path=payload.export_path
        ):
            if chunk.get("type") == "final":
                final_payload = dict(chunk.get("data") or {})
        if final_payload is not None:
            rows = list(final_payload.get("sql_result") or [])
            return SampleExtractResponse(
                turn_number=final_payload.get("turn_number"),
                query=final_payload.get("query") or payload.requirement,
                sql=final_payload.get("sql") or "",
                row_count=len(rows),
                rows=rows,
                answer=final_payload.get("answer") or "",
                sample_table="",
                export_path=final_payload.get("export_path") or None,
                need_clarification=bool(final_payload.get("need_clarification")),
            )

    if payload.hints:
        mapping_text = "\n".join(
            f"- {hint.csv_column} → {hint.table_name}.{hint.column_name}"
            for hint in payload.hints
        )
        requirement = (
            f"{requirement}\n\n【用户已确认的字段映射】\n{mapping_text}"
        )

    sql, rows, clarify = await build_and_run_extract(
        requirement=requirement,
        sample_table=sample_table,
        tables=tables,
        columns=visible_columns,
        dw_repository=dw_repository,
    )

    if clarify:
        turn_number = None
        if payload.thread_id:
            history_repository = ConversationHistoryMySQLRepository(session)
            turn_number = await history_repository.append_turn(
                user_id=current_user.user_id,
                thread_id=payload.thread_id,
                checkpoint_thread_id=f"{current_user.user_id}::{payload.thread_id}",
                user_message=payload.requirement,
                assistant_message=clarify,
                resolved_query=payload.requirement,
                generated_sql=sql or None,
                sql_result=[],
            )
            await conversation_service.remember_turn(
                SessionIdentity(
                    user_id=current_user.user_id, thread_id=payload.thread_id
                ),
                requirement,
                clarify,
            )
        return SampleExtractResponse(
            turn_number=turn_number,
            query=payload.requirement,
            sql=sql,
            row_count=0,
            rows=[],
            answer=clarify,
            sample_table=sample_table.table_name,
            export_path=None,
            need_clarification=True,
        )

    export_path = export_rows(rows, payload.export_path)
    answer = await build_extract_answer(requirement, sql, rows, export_path)

    turn_number = None
    if payload.thread_id:
        history_repository = ConversationHistoryMySQLRepository(session)
        turn_number = await history_repository.append_turn(
            user_id=current_user.user_id,
            thread_id=payload.thread_id,
            checkpoint_thread_id=f"{current_user.user_id}::{payload.thread_id}",
            user_message=payload.requirement,
            assistant_message=answer,
            resolved_query=payload.requirement,
            generated_sql=sql,
            sql_result=rows[:200],
        )
        await conversation_service.remember_turn(
            SessionIdentity(user_id=current_user.user_id, thread_id=payload.thread_id),
            requirement,
            answer,
        )

    return SampleExtractResponse(
        turn_number=turn_number,
        query=payload.requirement,
        sql=sql,
        row_count=len(rows),
        rows=rows,
        answer=answer,
        sample_table=sample_table.table_name,
        export_path=export_path,
    )
