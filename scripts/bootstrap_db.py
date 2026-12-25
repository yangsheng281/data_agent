"""沙箱内初始化元数据表。

remote 沙箱用平台 ob（MySQL 协议）承载元数据库，表结构单一来源仍是
``docker/mysql/init.sql``。本脚本把该文件里的建表语句以幂等方式应用到
``OB_*`` 指向的库（跳过 CREATE DATABASE / GRANT / USE / DROP，CREATE TABLE
改写为 CREATE TABLE IF NOT EXISTS）。

用法（沙箱内，用项目 conda env 的解释器）：

    /opt/conda/envs/<env_name>/bin/python scripts/bootstrap_db.py
"""

import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.ext.asyncio import create_async_engine

from app.conf.app_config import app_config


SCHEMA_FILE = Path(__file__).parents[1] / "docker" / "mysql" / "init.sql"

_SKIP_PREFIXES = (
    "SET NAMES",
    "CREATE DATABASE",
    "GRANT",
    "USE ",
    "DROP TABLE",
)


def _statements(sql_text: str) -> list[str]:
    """按分号切分 SQL，过滤库级语句并把建表改为幂等。"""
    statements = []
    for raw in sql_text.split(";"):
        statement = raw.strip()
        if not statement:
            continue
        upper = statement.upper().lstrip()
        if any(upper.startswith(prefix) for prefix in _SKIP_PREFIXES):
            continue
        statement = re.sub(
            r"(?i)^CREATE\s+TABLE\s+(IF\s+NOT\s+EXISTS\s+)?`?([A-Za-z0-9_]+)`?",
            lambda m: f"CREATE TABLE IF NOT EXISTS `{m.group(2)}`",
            statement,
            count=1,
        )
        statements.append(statement)
    return statements


async def main() -> int:
    if not app_config.ob.host:
        print("OB_ENDPOINTS 为空，无法初始化元数据库", file=sys.stderr)
        return 2
    if not SCHEMA_FILE.exists():
        print(f"未找到表结构文件: {SCHEMA_FILE}", file=sys.stderr)
        return 2

    engine = create_async_engine(app_config.ob.url(), pool_pre_ping=True)
    statements = _statements(SCHEMA_FILE.read_text(encoding="utf-8"))
    applied = 0
    async with engine.begin() as conn:
        for statement in statements:
            await conn.exec_driver_sql(statement)
            applied += 1
    await engine.dispose()
    print(f"BOOTSTRAP_DB_OK db={app_config.ob.database} statements={applied}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
