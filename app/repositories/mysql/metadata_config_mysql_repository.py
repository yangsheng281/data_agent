from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class MetadataConfigMySQLRepository:
    """元数据 YAML 配置持久化仓储。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_configs(self, page: int, page_size: int) -> tuple[list[dict], int]:
        """分页获取所有配置列表（全局可见）。"""
        # 1. 查询总数
        count_result = await self.session.execute(text("SELECT COUNT(*) FROM metadata_config"))
        total = int(count_result.scalar_one())

        # 2. 分页查询
        result = await self.session.execute(
            text(
                """
                SELECT id, config_name, description, content, created_by, updated_by,
                       created_at, updated_at
                FROM metadata_config
                ORDER BY updated_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"limit": page_size, "offset": (page - 1) * page_size},
        )
        return [dict(row) for row in result.mappings().fetchall()], total

    async def get_config(self, config_id: int) -> dict | None:
        """获取指定配置（全局可见）。"""
        result = await self.session.execute(
            text(
                """
                SELECT id, config_name, description, content, created_by, updated_by,
                       created_at, updated_at
                FROM metadata_config
                WHERE id = :config_id
                """
            ),
            {"config_id": config_id},
        )
        row = result.mappings().first()
        return dict(row) if row else None

    async def delete_config(self, config_id: int) -> bool:
        """删除指定配置。"""
        result = await self.session.execute(
            text(
                """
                DELETE FROM metadata_config
                WHERE id = :config_id
                """
            ),
            {"config_id": config_id},
        )
        await self.session.commit()
        return result.rowcount > 0

    async def create_config(
        self,
        config_name: str,
        description: str | None,
        content: str,
        created_by: str,
    ) -> dict:
        """创建元数据配置。"""
        await self.session.execute(
            text(
                """
                INSERT INTO metadata_config (config_name, description, content, created_by, updated_by)
                VALUES (:config_name, :description, :content, :created_by, :updated_by)
                """
            ),
            {
                "config_name": config_name,
                "description": description,
                "content": content,
                "created_by": created_by,
                "updated_by": created_by,
            },
        )
        # 必须在 commit 前获取 ID，确保在同一个事务/连接中
        result = await self.session.execute(text("SELECT LAST_INSERT_ID()"))
        config_id = int(result.scalar_one())
        
        await self.session.commit()

        config = await self.get_config(config_id=config_id)
        if config is None:
            raise RuntimeError(f"元数据配置创建失败: 无法获取 ID 为 {config_id} 的配置")
        return config

    async def update_config(
        self,
        config_id: int,
        config_name: str,
        description: str | None,
        content: str,
        updated_by: str,
    ) -> dict:
        """更新配置信息。"""
        await self.session.execute(
            text(
                """
                UPDATE metadata_config
                SET config_name = :config_name,
                    description = :description,
                    content = :content,
                    updated_by = :updated_by,
                    updated_at = CURRENT_TIMESTAMP(3)
                WHERE id = :config_id
                """
            ),
            {
                "config_id": config_id,
                "config_name": config_name,
                "description": description,
                "content": content,
                "updated_by": updated_by,
            },
        )
        await self.session.commit()
        config = await self.get_config(config_id=config_id)
        if config is None:
            raise RuntimeError(f"元数据配置更新失败: ID {config_id}")
        return config
