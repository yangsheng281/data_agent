"""运行时配置加载。

配置来自 ``conf/app_config.yaml``，其中所有连接字段都是环境变量占位符
（``${oc.env:VAR,default}``），由沙箱按需注入的环境变量解析；代码只读取本项目
配置文件，不散读环境变量（见 acip-skills references/credentials.md §2.1）。
"""

import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

from omegaconf import OmegaConf


# --------------------------------------------------------------------------- #
# 日志
# --------------------------------------------------------------------------- #
@dataclass
class File:
    enable: bool
    level: str
    path: str
    rotation: str
    retention: str


@dataclass
class Console:
    enable: bool
    level: str


@dataclass
class LoggingConfig:
    file: File
    console: Console


# --------------------------------------------------------------------------- #
# 中间件 / 数据源
# --------------------------------------------------------------------------- #
@dataclass
class MySQLConfig:
    """元数据库（平台 ob，MySQL 协议）。"""

    scheme: str
    host: str
    port: int
    user: str
    password: str
    database: str

    def url(self) -> str:
        scheme = self.scheme or "mysql"
        return (
            f"{scheme}+asyncmy://{quote_plus(self.user)}:{quote_plus(self.password)}"
            f"@{self.host}:{self.port}/{self.database}?charset=utf8mb4"
        )


@dataclass
class WarehouseConfig:
    """数据仓库连接（沙箱内用 ob 实例模拟原 Hive 数仓）。"""

    scheme: str
    host: str
    port: int
    username: str
    password: str
    database: str
    default_schema: str = ""

    def url(self) -> str:
        scheme = self.scheme or "mysql"
        return (
            f"{scheme}+asyncmy://{quote_plus(self.username)}:{quote_plus(self.password)}"
            f"@{self.host}:{self.port}/{self.database}?charset=utf8mb4"
        )


@dataclass
class QdrantConfig:
    scheme: str
    host: str
    port: int
    api_key: str
    embedding_size: int
    # 远端 qdrant 批量写入可能超过默认 5s 读超时
    timeout: int = 60
    # 平台 qdrant 端点只提供 gRPC，默认走 gRPC 传输
    grpc: bool = True
    # 平台只授权 scope 集合（QDRANT_COLLECTIONS）；空白时各仓储用自己的集合名
    collection: str = ""

    def url(self) -> str:
        return f"{self.scheme or 'http'}://{self.host}:{self.port}"


@dataclass
class ESConfig:
    scheme: str
    host: str
    port: int
    api_key: str
    index_name: str

    def url(self) -> str:
        return f"{self.scheme or 'http'}://{self.host}:{self.port}"


@dataclass
class RedisConfig:
    scheme: str
    host: str
    port: int
    username: str
    password: str
    db: int

    def url(self) -> str:
        scheme = self.scheme or "redis"
        auth = ""
        if self.username or self.password:
            auth = f"{quote_plus(self.username or '')}:{quote_plus(self.password or '')}@"
        return f"{scheme}://{auth}{self.host}:{self.port}/{self.db}"


# --------------------------------------------------------------------------- #
# 模型
# --------------------------------------------------------------------------- #
@dataclass
class EmbeddingConfig:
    api_key: str
    base_url: str
    model: str
    provider: str = "openai"
    dimensions: int | None = None
    chunk_size: int = 10
    max_retries: int = 2
    request_timeout: float = 30.0
    check_embedding_ctx_length: bool = False
    encoding_format: str = "float"


@dataclass
class LLMConfig:
    model_name: str
    api_key: str
    base_url: str
    provider: str = "openai"
    enable_thinking: bool = False


@dataclass
class ExportConfig:
    """查询结果导出配置。``dir`` 相对路径基于项目根，绝对路径原样使用。"""

    dir: str


@dataclass
class AppConfig:
    logging: LoggingConfig
    ob: MySQLConfig
    warehouse: WarehouseConfig
    qdrant: QdrantConfig
    es: ESConfig
    redis: RedisConfig
    embedding: EmbeddingConfig
    llm: LLMConfig
    export: ExportConfig


# --------------------------------------------------------------------------- #
# 解析
# --------------------------------------------------------------------------- #
_DEFAULT_PORTS = {"ob": 3306, "warehouse": 3306, "qdrant": 6333, "es": 9200, "redis": 6379}


def _first_endpoint(endpoints: str, default_port: int) -> tuple[str, int]:
    """把 ``${X_ENDPOINTS}`` 解析成 ``(host, port)``。

    兼容 ``host:port`` / ``scheme://host:port`` / 逗号分隔多端点 / JSON 列表；
    缺端口时使用 ``default_port``。
    """
    if not endpoints:
        return "", default_port
    raw = str(endpoints).strip()
    if raw.startswith("["):
        try:
            items = json.loads(raw)
        except json.JSONDecodeError:
            items = [raw.strip("[]")]
        raw = str(items[0]).strip() if items else ""
    else:
        raw = raw.split(",")[0].strip()
    if "://" in raw:
        raw = raw.split("://", 1)[1]
    raw = raw.split("/", 1)[0]
    if ":" in raw:
        host, _, port = raw.rpartition(":")
        return host, int(port) if port.isdigit() else default_port
    return raw, default_port


def _value(section, key: str, default):
    """从配置段取字段，缺失或 None 时回退默认值。"""
    value = section.get(key, default) if section is not None else default
    return default if value is None else value


def _to_int(value, default: int) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _to_float(value, default: float) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def _to_bool(value, default: bool) -> bool:
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def _build_app_config(raw) -> AppConfig:
    logging_raw = raw.get("logging", {}) or {}
    file_raw = logging_raw.get("file", {}) or {}
    console_raw = logging_raw.get("console", {}) or {}

    ob_raw = raw.get("ob")
    ob_host, ob_port = _first_endpoint(_value(ob_raw, "endpoints", ""), _DEFAULT_PORTS["ob"])
    ob = MySQLConfig(
        scheme=str(_value(ob_raw, "scheme", "mysql")),
        host=ob_host,
        port=ob_port,
        user=str(_value(ob_raw, "username", "")),
        password=str(_value(ob_raw, "password", "")),
        database=str(_value(ob_raw, "database", "")),
    )

    warehouse_raw = raw.get("warehouse")
    wh_host, wh_port = _first_endpoint(
        _value(warehouse_raw, "endpoints", ""), _DEFAULT_PORTS["warehouse"]
    )
    warehouse = WarehouseConfig(
        scheme=str(_value(warehouse_raw, "scheme", "mysql")),
        host=wh_host,
        port=wh_port,
        username=str(_value(warehouse_raw, "username", "")),
        password=str(_value(warehouse_raw, "password", "")),
        # 未显式配置数仓库时回退到元数据库（沙箱里两者共用同一个 ob 库）
        database=str(_value(warehouse_raw, "database", "") or ob.database),
        default_schema=str(_value(warehouse_raw, "default_schema", "") or ""),
    )

    qdrant_raw = raw.get("qdrant")
    qd_host, qd_port = _first_endpoint(
        _value(qdrant_raw, "endpoints", ""), _DEFAULT_PORTS["qdrant"]
    )
    qdrant = QdrantConfig(
        scheme=str(_value(qdrant_raw, "scheme", "http")),
        host=qd_host,
        port=qd_port,
        api_key=str(_value(qdrant_raw, "api_key", "")),
        embedding_size=_to_int(_value(qdrant_raw, "embedding_size", 1024), 1024),
        timeout=_to_int(_value(qdrant_raw, "timeout", 60), 60),
        grpc=_to_bool(_value(qdrant_raw, "grpc", True), True),
        collection=str(_value(qdrant_raw, "collection", "")),
    )

    es_raw = raw.get("es")
    es_host, es_port = _first_endpoint(_value(es_raw, "endpoints", ""), _DEFAULT_PORTS["es"])
    es = ESConfig(
        scheme=str(_value(es_raw, "scheme", "http")),
        host=es_host,
        port=es_port,
        api_key=str(_value(es_raw, "api_key", "")),
        index_name=str(_value(es_raw, "index_name", "data_agent")),
    )

    redis_raw = raw.get("redis")
    redis_host, redis_port = _first_endpoint(
        _value(redis_raw, "endpoints", ""), _DEFAULT_PORTS["redis"]
    )
    redis = RedisConfig(
        scheme=str(_value(redis_raw, "scheme", "redis")),
        host=redis_host,
        port=redis_port,
        username=str(_value(redis_raw, "username", "")),
        password=str(_value(redis_raw, "password", "")),
        db=_to_int(_value(redis_raw, "db", 0), 0),
    )

    embedding_raw = raw.get("embedding")
    embedding = EmbeddingConfig(
        api_key=str(_value(embedding_raw, "api_key", "")),
        base_url=str(_value(embedding_raw, "base_url", "")),
        model=str(_value(embedding_raw, "model", "text-embedding-v4")),
        provider=str(_value(embedding_raw, "provider", "openai")),
        dimensions=_to_int(_value(embedding_raw, "dimensions", 1024), 1024),
        chunk_size=_to_int(_value(embedding_raw, "chunk_size", 10), 10),
        max_retries=_to_int(_value(embedding_raw, "max_retries", 2), 2),
        request_timeout=_to_float(_value(embedding_raw, "request_timeout", 30.0), 30.0),
        check_embedding_ctx_length=_to_bool(
            _value(embedding_raw, "check_embedding_ctx_length", False), False
        ),
        encoding_format=str(_value(embedding_raw, "encoding_format", "float")),
    )

    llm_raw = raw.get("llm")
    llm = LLMConfig(
        model_name=str(_value(llm_raw, "model_name", "qwen-max")),
        api_key=str(_value(llm_raw, "api_key", "")),
        base_url=str(_value(llm_raw, "base_url", "")),
        provider=str(_value(llm_raw, "provider", "openai")),
        enable_thinking=_to_bool(_value(llm_raw, "enable_thinking", False), False),
    )

    export_raw = raw.get("export")
    export = ExportConfig(dir=str(_value(export_raw, "dir", "exports") or "exports"))

    logging = LoggingConfig(
        file=File(
            enable=_to_bool(_value(file_raw, "enable", True), True),
            level=str(_value(file_raw, "level", "INFO")),
            path=str(_value(file_raw, "path", "logs")),
            rotation=str(_value(file_raw, "rotation", "00:00")),
            retention=str(_value(file_raw, "retention", "7 days")),
        ),
        console=Console(
            enable=_to_bool(_value(console_raw, "enable", True), True),
            level=str(_value(console_raw, "level", "INFO")),
        ),
    )

    return AppConfig(
        logging=logging,
        ob=ob,
        warehouse=warehouse,
        qdrant=qdrant,
        es=es,
        redis=redis,
        embedding=embedding,
        llm=llm,
        export=export,
    )


config_file = Path(__file__).parents[2] / "conf" / "app_config.yaml"

app_config: AppConfig = _build_app_config(OmegaConf.load(config_file))
