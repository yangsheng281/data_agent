"""ACIP 沙箱端到端冒烟脚本：数仓建表 → 元数据同步 → Text2SQL 全链路。

前提：run 沙箱里已经跑起了本项目的 API 服务（``scripts/run_server.py``）。
脚本把「Hive 数仓」的演示表建在平台 ob 上，然后用 HTTP 接口走完整流程：

1. 注册/登录演示用户（首个注册用户自动成为管理员，元数据接口需要管理员）
2. 写入元数据配置并同步（表/字段/指标入 ob，向量入 qdrant，取值入 es）
3. 调用 ``POST /api/text2sql/query`` 跑「召回 → 过滤 → 生成 SQL → 校验 → 执行 → 作答」
4. 打印 ob 表计数与 qdrant 向量点数，便于确认各中间件是否真的写进去了

用 ``python scripts/smoke_text2sql.py`` 运行；``--base-url`` 可指向其他地址。
"""

import argparse
import asyncio
import os
import sys

import asyncmy
import httpx

DEMO_TABLES = [
    "CREATE TABLE IF NOT EXISTS demo_orders ("
    "order_id BIGINT PRIMARY KEY, user_id VARCHAR(64), amount DECIMAL(10,2), "
    "order_status VARCHAR(16), created_at DATETIME)",
    "CREATE TABLE IF NOT EXISTS demo_user ("
    "user_id VARCHAR(64) PRIMARY KEY, user_name VARCHAR(64), city VARCHAR(32), level INT)",
]

DEMO_ROWS = [
    "INSERT IGNORE INTO demo_orders VALUES "
    "(1,'u1',100.50,'paid','2026-01-01 10:00:00'),"
    "(2,'u2',200.00,'refund','2026-01-02 11:00:00'),"
    "(3,'u3',300.00,'paid','2026-01-03 12:00:00')",
    "INSERT IGNORE INTO demo_user VALUES "
    "('u1','张三','北京',1),('u2','李四','上海',2),('u3','王五','北京',3)",
]

DEMO_DRAFT = {
    "config_name": "acip_demo_meta",
    "description": "ACIP 沙箱演示元数据",
    "draft": {
        "tables": [
            {
                "name": "demo_orders",
                "role": "fact",
                "description": "订单事实表",
                "columns": [
                    {"name": "order_id", "role": "dimension", "description": "订单编号"},
                    {"name": "user_id", "role": "dimension", "description": "用户编号"},
                    {"name": "amount", "role": "measure", "description": "订单金额"},
                    {"name": "order_status", "role": "dimension", "description": "订单状态",
                     "sync": True},
                    {"name": "created_at", "role": "dimension", "description": "下单时间"},
                ],
            },
            {
                "name": "demo_user",
                "role": "dimension",
                "description": "用户维表",
                "columns": [
                    {"name": "user_id", "role": "dimension", "description": "用户编号"},
                    {"name": "user_name", "role": "dimension", "description": "用户姓名", "sync": True},
                    {"name": "city", "role": "dimension", "description": "所在城市", "sync": True},
                ],
            },
        ],
        "metrics": [
            {
                "name": "订单总额",
                "description": "订单金额之和",
                "relevant_columns": ["demo_orders.amount"],
                "alias": ["GMV", "成交额"],
                "sql_examples": ["SELECT SUM(amount) AS `订单总额` FROM demo_orders"],
            }
        ],
    },
}


def _oceanbase_endpoint() -> tuple[str, int]:
    endpoint = os.environ.get("OB_ENDPOINTS", "").split(",")[0].strip()
    if not endpoint:
        raise RuntimeError("缺少 OB_ENDPOINTS：该脚本要在平台 test/run 沙箱内执行")
    host, _, port = endpoint.rpartition(":")
    return host, int(port)


async def _connect():
    host, port = _oceanbase_endpoint()
    return await asyncmy.connect(
        host=host,
        port=port,
        user=os.environ["OB_USERNAME"],
        password=os.environ["OB_PASSWORD"],
        db=os.environ["OB_DATABASE"],
    )


async def _run_sql(statements: list[str]) -> None:
    conn = await _connect()
    try:
        cursor = conn.cursor()
        for statement in statements:
            await cursor.execute(statement)
        await conn.commit()
        await cursor.close()
    finally:
        conn.close()


async def _count_rows(tables: list[str]) -> None:
    conn = await _connect()
    try:
        cursor = conn.cursor()
        for table in tables:
            await cursor.execute(f"SELECT COUNT(*) FROM {table}")
            print(f"OB_COUNT {table}={(await cursor.fetchone())[0]}")
        await cursor.close()
    finally:
        conn.close()


async def _qdrant_summary() -> None:
    from qdrant_client import AsyncQdrantClient

    endpoint = os.environ.get("QDRANT_ENDPOINTS", "").split(",")[0].strip()
    collection = os.environ.get("QDRANT_COLLECTIONS")
    if not endpoint or not collection:
        print("QDRANT_SKIP 缺少 QDRANT_ENDPOINTS/QDRANT_COLLECTIONS")
        return
    host, _, port = endpoint.rpartition(":")
    client = AsyncQdrantClient(
        host=host, port=int(port), api_key=os.environ.get("QDRANT_API_KEY"),
        prefer_grpc=True, https=False, check_compatibility=False,
    )
    try:
        info = await client.get_collection(collection)
        size = info.config.params.vectors.size
        points = await client.query_points(collection, query=[0.1] * size, limit=200)
        kinds = sorted({str(p.payload.get("kind")) for p in points.points})
        print(f"QDRANT dim={size} points={info.points_count} kinds={kinds}")
    finally:
        await client.close()


async def _auth(client: httpx.AsyncClient) -> str:
    credentials = {"user_name": "acip_demo", "password": "Acip12345"}
    response = await client.post(
        "/api/auth/register", json={**credentials, "confirm_password": "Acip12345"}
    )
    if response.status_code not in (200, 201):
        response = await client.post("/api/auth/login", json=credentials)
    response.raise_for_status()
    print(f"AUTH status={response.status_code}")
    return response.json()["access_token"]


async def main(base_url: str, message: str) -> int:
    print("SMOKE_STEP 建演示数仓表")
    await _run_sql(DEMO_TABLES + DEMO_ROWS)

    async with httpx.AsyncClient(base_url=base_url, timeout=180) as client:
        token = await _auth(client)
        headers = {"Authorization": f"Bearer {token}"}

        print("SMOKE_STEP 写入元数据配置")
        response = await client.post("/api/metadata/configs", json=DEMO_DRAFT, headers=headers)
        response.raise_for_status()
        config_id = response.json()["id"]
        print(f"METADATA_CONFIG id={config_id}")

        print("SMOKE_STEP 同步元数据")
        response = await client.post(f"/api/metadata/configs/{config_id}/sync", headers=headers)
        print(f"METADATA_SYNC status={response.status_code} body={response.text[:200]}")

        print(f"SMOKE_STEP Text2SQL：{message}")
        response = await client.post(
            "/api/text2sql/query",
            json={"thread_id": "acip-smoke", "message": message, "timeout_seconds": 120,
                  "use_cache": False},
            headers=headers,
        )
        print(f"TEXT2SQL status={response.status_code}")
        print(f"TEXT2SQL_BODY {response.text[:2000]}")
        if response.status_code != 200:
            return 1
        payload = response.json()
        print(f"TEXT2SQL_SQL {payload.get('sql')}")
        print(f"TEXT2SQL_ANSWER {payload.get('answer')}")

    print("SMOKE_STEP 校验各中间件数据")
    await _count_rows(["metadata_config", "table_info", "column_info", "metric_info"])
    await _qdrant_summary()
    print("SMOKE_DONE")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ACIP 沙箱 Text2SQL 端到端冒烟")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--message", default="订单总额是多少？")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.base_url, args.message)))
