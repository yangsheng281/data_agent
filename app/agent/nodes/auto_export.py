"""按用户问题里给出的路径自动落盘查询结果。

用户说“把数据提取到 E 盘 / E:\\data\\x.csv”时，不再需要点前端导出按钮：
查询执行成功后直接写 CSV，并把真实路径回填到最终回复。
路径不在白名单（项目目录 / EXPORT_DIR / 本机 E、D 盘）内时只告警，不阻断查询。
"""

from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState
from app.core.exceptions import AppException
from app.core.log import logger
from app.services.export_service import (
    detect_export_target,
    export_target_from_path,
    save_csv,
)


def _last_human_text(state: DataAgentState) -> str:
    for message in reversed(state.get("messages") or []):
        text = getattr(message, "content", "")
        if isinstance(text, str) and text.strip():
            return text
    return ""


async def auto_export(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "自动导出结果", "status": "running"})

    rows = state.get("sql_result") or []
    if not rows:
        writer({"type": "progress", "step": "自动导出结果", "status": "success"})
        return {}

    # 优先级：前端“提数路径”输入框 > 改写后的 query > 原始消息
    target = export_target_from_path(state.get("export_target_hint") or "")
    if target is None:
        target = detect_export_target(state.get("query") or "") or detect_export_target(
            _last_human_text(state)
        )
    if target is None:
        writer({"type": "progress", "step": "自动导出结果", "status": "success"})
        return {}

    try:
        result = save_csv(rows, "novasql_result", target=target)
    except AppException as e:
        writer({"type": "progress", "step": "自动导出结果", "status": "error"})
        logger.warning(f"自动导出失败: {e.message}")
        return {"export_error": e.message}
    except Exception as e:  # noqa: BLE001 - 导出失败不应中断查询主流程
        writer({"type": "progress", "step": "自动导出结果", "status": "error"})
        logger.warning(f"自动导出失败: {type(e).__name__}: {e}")
        return {"export_error": f"{type(e).__name__}: {e}"}

    writer(
        {
            "type": "export_saved",
            "data": {
                "file_name": result.file_name,
                "saved_path": result.saved_path,
                "row_count": result.row_count,
            },
        }
    )
    writer({"type": "progress", "step": "自动导出结果", "status": "success"})
    logger.info(f"已按用户指定路径自动导出: {result.saved_path} rows={result.row_count}")
    return {"export_path": result.saved_path}
