from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Sequence

from sqlalchemy.ext.asyncio import AsyncEngine

from app.conf.app_config import WarehouseConfig


def _json_safe(value):
    """把数仓取值转成可 JSON 序列化的形式。

    ob/MySQL 协议下 ``DECIMAL``/日期/二进制列会返回 ``Decimal``、``datetime``、
    ``bytes`` 等类型，直接写进 JSON 字段（示例值）或塞进接口响应会报
    ``Object of type Decimal is not JSON serializable``。这里统一收敛成
    int/float/str/None。
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        # 整数值的定点数按 int 返回，其余按 float，避免出现 Decimal 字符串
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _escape_percent(sql: str) -> str:
    """转义 SQL 里的 ``%``。

    SQLAlchemy 的 ``exec_driver_sql`` 即使不传参数，也会把空元组交给 DBAPI，
    而 asyncmy 对 args 非 None 的语句执行 ``query % args``。用户 SQL 里只要有
    ``score % 10`` 这类写法就会报 ``not enough arguments for format string``；
    这里把 ``%`` 转成 ``%%``，由驱动还原成单个 ``%``。
    """
    return sql.replace("%", "%%")


class DWRepository:
    """数据仓库仓储。

    沙箱内数仓由平台 ob（MySQL 协议）承载，替代原先的 Hive + pyhive；对外接口与
    原 ``DWHiveRepository`` 保持一致：列类型/取值、库信息、SQL 校验与执行。
    """

    def __init__(self, engine: AsyncEngine, config: WarehouseConfig):
        self.engine = engine
        self.config = config

    def _get_fully_qualified(self, table_name: str) -> str:
        """表名不带库名前缀时按 ``default_schema`` 补全（默认不补）。"""
        if "." in table_name or not self.config.default_schema:
            return table_name
        return f"{self.config.default_schema}.{table_name}"

    async def get_column_types(self, table_name: str) -> dict[str, str]:
        """DESCRIBE 表，返回列名到类型的映射。"""
        full_name = self._get_fully_qualified(table_name)
        async with self.engine.connect() as conn:
            result = await conn.exec_driver_sql(f"DESCRIBE {full_name}")
            rows = result.fetchall()
        return {row[0]: row[1] for row in rows if row[0]}

    async def get_column_values(
        self, table_name: str, column_name: str, limit: int = 100
    ) -> list:
        """查询某列的去重取值（带行数上限）。"""
        full_name = self._get_fully_qualified(table_name)
        async with self.engine.connect() as conn:
            result = await conn.exec_driver_sql(
                f"SELECT DISTINCT {column_name} FROM {full_name} LIMIT {int(limit)}"
            )
            return [_json_safe(row[0]) for row in result.fetchall()]

    async def get_db_info(self) -> dict:
        """返回数仓版本与当前库名。"""
        async with self.engine.connect() as conn:
            version = (await conn.exec_driver_sql("SELECT VERSION()")).scalar()
            database = (await conn.exec_driver_sql("SELECT DATABASE()")).scalar()
        return {"version": version, "database": database}

    async def validate_sql(self, sql: str):
        """用 EXPLAIN 校验 SQL 是否可被数仓解析。"""
        async with self.engine.connect() as conn:
            await conn.exec_driver_sql(_escape_percent(f"EXPLAIN {sql}"))

    async def execute_sql(self, sql: str) -> list[dict]:
        """执行 SQL 并返回字典行列表。"""
        async with self.engine.connect() as conn:
            result = await conn.exec_driver_sql(_escape_percent(sql))
            if not result.returns_rows:
                # DDL / DML（建样本表、插入数据）不返回结果集，需要显式提交
                await conn.commit()
                return []
            columns = list(result.keys())
            return [
                {column: _json_safe(value) for column, value in zip(columns, row)}
                for row in result.fetchall()
            ]

    async def execute_sql_with_params(
        self, sql: str, params: Sequence[Any]
    ) -> list[dict]:
        """参数化执行 SQL（``%s`` 占位）。

        上传样本的过滤值来自用户文件，必须走参数绑定，不能拼进 SQL 文本。
        这里不做 ``%`` 转义：占位符本身依赖驱动的 ``query % args`` 行为。
        """
        async with self.engine.connect() as conn:
            result = await conn.exec_driver_sql(sql, tuple(params))
            if not result.returns_rows:
                await conn.commit()
                return []
            columns = list(result.keys())
            return [
                {column: _json_safe(value) for column, value in zip(columns, row)}
                for row in result.fetchall()
            ]
