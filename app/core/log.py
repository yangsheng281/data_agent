import sys
import tempfile
from pathlib import Path

from loguru import logger

from app.conf.app_config import app_config


def _writable_log_dir(path: Path) -> Path | None:
    """返回可写的日志目录。

    项目的运行目录在 ACIP 沙箱里是只读挂载（相对路径 ``logs`` 建不出来），
    此时退回进程可写的临时目录；两者都不可写时返回 ``None``，调用方只用
    控制台日志，避免因为日志目录不可写导致整个服务起不来。
    """
    for candidate in (path, Path(tempfile.gettempdir()) / "novasql-logs"):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        except OSError:
            continue
    return None


log_format = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
    "<level>{message}</level>"
)

logger.remove()
if app_config.logging.console.enable:
    logger.add(sink=sys.stdout, level=app_config.logging.console.level, format=log_format)
if app_config.logging.file.enable:
    log_dir = _writable_log_dir(Path(app_config.logging.file.path))
    if log_dir is None:
        print(
            f"[log] 日志目录不可写（{app_config.logging.file.path}），已关闭文件日志",
            file=sys.stderr,
        )
    else:
        logger.add(
            sink=log_dir / "app_{time:YYYY-MM-DD}.log",
            level=app_config.logging.file.level,
            format=log_format,
            rotation=app_config.logging.file.rotation,
            retention=app_config.logging.file.retention,
            encoding="utf-8",
        )
