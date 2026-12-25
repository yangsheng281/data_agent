"""NovaSQL 服务启动入口（沙箱 / 本地通用）。

- 不依赖调用方 cwd：把项目根加入 sys.path
- 启动前打印关键诊断（中间件地址、模型配置、环境变量是否到位）
- 用 uvicorn 起 ``app.server:app``，绑定 0.0.0.0:<PORT>（默认 8000）
"""

import os
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    from app.conf.app_config import app_config

    print(
        "RUN_SERVER_START "
        f"ob={app_config.ob.host}:{app_config.ob.port}/{app_config.ob.database} "
        f"warehouse={app_config.warehouse.host}:{app_config.warehouse.port}/{app_config.warehouse.database} "
        f"qdrant={app_config.qdrant.url()} "
        f"es={app_config.es.url()} "
        f"redis={app_config.redis.host}:{app_config.redis.port}/{app_config.redis.db} "
        f"llm_base_url={app_config.llm.base_url or '<empty>'} "
        f"llm_model={app_config.llm.model_name} "
        f"embedding_provider={app_config.embedding.provider}",
        flush=True,
    )
    print(
        "RUN_SERVER_ENV_CHECK "
        f"LLM_BASE_URL={os.environ.get('LLM_BASE_URL', '<unset>')} "
        f"EMBEDDING_PROVIDER={os.environ.get('EMBEDDING_PROVIDER', '<unset>')} "
        f"OB_ENDPOINTS={os.environ.get('OB_ENDPOINTS', '<unset>')}",
        flush=True,
    )

    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app.server:app", host="0.0.0.0", port=port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
