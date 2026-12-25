"""查询结果导出为 CSV。

落盘目录优先级（对应“数据不落 C 盘”的约定）：
1. 配置的 ``EXPORT_DIR``（local 模式指向 E 盘）
2. 项目根 ``exports/``（项目本身在 E 盘）
3. 进程工作目录 ``exports/``
4. 系统临时目录（最后的兜底，可能落在 C 盘，返回值里用 ``fallback`` 标记）

CSV 使用 UTF-8 BOM 编码，Excel 双击打开不会乱码。
"""

from __future__ import annotations

import csv
import io
import json
import re
import tempfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.conf.app_config import app_config
from app.core.exceptions import AppException
from app.core.log import logger


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ExportResult:
    file_name: str
    saved_path: str
    row_count: int
    column_count: int
    # 是否退回了备用目录（配置目录不可写时为 True）
    fallback: bool


@dataclass(frozen=True)
class ExportTarget:
    """用户在原问题里指定的导出目标。"""

    raw: str
    path: Path
    explicit_file: bool


# “导出/写入/提取到/保存到”这类动词出现，才认为用户要求自动落盘
_EXPORT_VERB_PATTERN = re.compile(
    r"(导出|写入|保存|输出|落盘|提取到|提取至|存到|放到|下载到)"
)
# Windows 绝对路径（遇到空白或中文标点即截断）
_PATH_PATTERN = re.compile(r"([A-Za-z]:[\\/][^\s，。；、\"'）)]*)")
# 只说了盘符，例如“提取到 E 盘”
_DRIVE_PATTERN = re.compile(r"([A-Za-z])\s*盘")


def _cell_to_text(value: Any) -> str:
    """把 SQL 结果里的值转成 CSV 单元格文本。"""
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, default=str)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def render_csv(rows: list[dict[str, Any]], columns: list[str] | None = None) -> bytes:
    """把查询结果渲染成 CSV 字节流（UTF-8 BOM，CRLF 行尾）。"""
    if not rows:
        raise AppException(400, "EXPORT_EMPTY", "没有可导出的查询结果")

    fieldnames = columns or list(rows[0].keys())
    if not fieldnames:
        raise AppException(400, "EXPORT_NO_COLUMNS", "查询结果没有可导出的列")

    stream = io.StringIO()
    writer = csv.DictWriter(
        stream, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\r\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _cell_to_text(row.get(key)) for key in fieldnames})
    return stream.getvalue().encode("utf-8-sig")


def _export_dir_candidates() -> list[Path]:
    configured = Path(app_config.export.dir or "exports")
    if not configured.is_absolute():
        configured = PROJECT_ROOT / configured
    return [
        configured,
        PROJECT_ROOT / "exports",
        Path.cwd() / "exports",
        Path(tempfile.gettempdir()) / "novasql-exports",
    ]


def resolve_export_dir() -> tuple[Path, bool]:
    """返回 (可写目录, 是否回退到备用目录)。"""
    for index, candidate in enumerate(_export_dir_candidates()):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            # 只读挂载上 mkdir 可能成功但写入失败，这里做一次真实写入探测
            probe = candidate / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return candidate, index > 0
        except OSError as e:
            logger.warning(f"导出目录不可用 {candidate}: {type(e).__name__}: {e}")
    raise AppException(500, "EXPORT_DIR_NOT_WRITABLE", "没有可写的导出目录")


def _safe_file_prefix(base_name: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z_-]+", "_", base_name or "").strip("_")
    return (cleaned or "novasql_export")[:40]


def _allowed_roots() -> list[Path]:
    """允许写入的根目录：项目根、项目 exports、EXPORT_DIR、本机 E/D 盘。"""
    roots = [PROJECT_ROOT, PROJECT_ROOT / "exports"]
    configured = Path(app_config.export.dir or "exports")
    if not configured.is_absolute():
        configured = PROJECT_ROOT / configured
    roots.append(configured)
    for letter in ("E", "D"):
        drive_root = Path(f"{letter}:/")
        if drive_root.is_dir():
            roots.append(drive_root)
    return roots


def _is_within(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


def detect_export_target(query: str) -> ExportTarget | None:
    """从用户问题里解析“把结果写到某路径”的意图。

    只认三类写法：显式路径（``E:\\data\\a.csv``）、只给盘符（``E 盘``）、
    或给了目录（``E:\\data``）。没有导出动词时一律返回 None。
    """
    text = (query or "").strip()
    if not text or not _EXPORT_VERB_PATTERN.search(text):
        return None

    match = _PATH_PATTERN.search(text)
    if match:
        raw = match.group(1).strip().rstrip("。，；、")
        path = Path(raw)
        return ExportTarget(raw=raw, path=path, explicit_file=bool(path.suffix))

    drive = _DRIVE_PATTERN.search(text)
    if drive:
        letter = drive.group(1).upper()
        default_dir = Path(app_config.export.dir or "exports")
        if not default_dir.is_absolute():
            default_dir = PROJECT_ROOT / default_dir
        if str(default_dir).replace("\\", "/").upper().startswith(f"{letter}:"):
            return ExportTarget(raw=f"{letter}盘", path=default_dir, explicit_file=False)
        return ExportTarget(
            raw=f"{letter}盘",
            path=Path(f"{letter}:/") / "novasql_exports",
            explicit_file=False,
        )
    return None


def export_target_from_path(raw: str) -> ExportTarget | None:
    """把前端“提数路径”输入框的值转成导出目标。

    支持绝对路径（目录或 ``.csv`` 文件）与相对路径（基于项目根）。
    """
    text = (raw or "").strip().strip('"').strip("'")
    if not text:
        return None
    path = Path(text)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return ExportTarget(raw=text, path=path, explicit_file=bool(path.suffix))


def resolve_export_path(target: ExportTarget, base_name: str) -> Path:
    """把导出目标解析成最终文件路径，并校验在白名单目录内。"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = _safe_file_prefix(base_name)

    if target.explicit_file:
        candidate = target.path
        if candidate.suffix.lower() != ".csv":
            candidate = candidate.with_suffix(".csv")
    else:
        candidate = target.path / f"{stem}_{timestamp}.csv"

    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    if candidate.exists() and candidate.is_dir():
        candidate = candidate / f"{stem}_{timestamp}.csv"

    if not any(_is_within(candidate, root) for root in _allowed_roots()):
        raise AppException(
            403,
            "EXPORT_PATH_FORBIDDEN",
            f"导出路径不在允许范围（项目目录 / EXPORT_DIR / 本机 E、D 盘）：{candidate}",
        )
    try:
        candidate.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise AppException(
            500, "EXPORT_DIR_NOT_WRITABLE", f"导出目录不可写：{e}"
        ) from e
    return candidate


def save_csv(
    rows: list[dict[str, Any]],
    base_name: str,
    columns: list[str] | None = None,
    target: ExportTarget | None = None,
) -> ExportResult:
    """把结果写成 CSV 文件并返回落盘信息。

    ``target`` 为空时使用配置目录（带备用目录回退）；非空时精确写到用户指定
    的位置，不做回退，避免“以为写到了 E 盘、其实落在临时目录”。
    """
    data = render_csv(rows, columns)
    if target is None:
        directory, fallback = resolve_export_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = directory / f"{_safe_file_prefix(base_name)}_{timestamp}.csv"
    else:
        path = resolve_export_path(target, base_name)
        fallback = False

    try:
        path.write_bytes(data)
    except OSError as e:
        raise AppException(
            500, "EXPORT_WRITE_FAILED", f"写入导出文件失败：{e}"
        ) from e

    fieldnames = columns or list(rows[0].keys())
    logger.info(f"查询结果导出成功: {path} rows={len(rows)} cols={len(fieldnames)}")
    return ExportResult(
        file_name=path.name,
        saved_path=str(path),
        row_count=len(rows),
        column_count=len(fieldnames),
        fallback=fallback,
    )
