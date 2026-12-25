from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine

from app.conf.app_config import WarehouseConfig, app_config


class WarehouseClientManager:
    """数据仓库连接管理器。

    remote 沙箱内没有 Hive：改用平台 ob（MySQL 协议）承载数仓查询，以模拟原
    Hive 数仓功能（见 .acip/config.yaml 的 middlewares）。
    """

    def __init__(self, config: WarehouseConfig):
        self.engine: AsyncEngine | None = None
        self.config = config

    def init(self):
        if not self.config.host:
            raise RuntimeError("数仓地址未配置（OB_ENDPOINTS 为空）")
        self.engine = create_async_engine(
            self.config.url(), pool_size=5, pool_pre_ping=True
        )

    async def close(self):
        if self.engine is None:
            return
        engine = self.engine
        self.engine = None
        await engine.dispose()


warehouse_client_manager = WarehouseClientManager(app_config.warehouse)
