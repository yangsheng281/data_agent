from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine, async_sessionmaker

from app.conf.app_config import MySQLConfig, app_config


class MySQLClientManager:
    """元数据库（平台 ob，MySQL 协议）连接管理器。"""

    def __init__(self, config: MySQLConfig):
        self.engine: AsyncEngine | None = None
        self.session_factory = None
        self.config = config

    def init(self):
        if not self.config.host:
            raise RuntimeError("元数据库地址未配置（OB_ENDPOINTS 为空）")
        self.engine = create_async_engine(
            self.config.url(), pool_size=10, pool_pre_ping=True
        )
        self.session_factory = async_sessionmaker(
            self.engine, autoflush=True, expire_on_commit=False
        )

    async def close(self):
        if self.engine is None:
            return

        engine = self.engine
        self.engine = None
        self.session_factory = None
        await engine.dispose()


mysql_client_manager = MySQLClientManager(app_config.ob)
