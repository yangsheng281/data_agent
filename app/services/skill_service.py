import uuid
import frontmatter
from typing import List, Optional

from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter, MarkdownHeaderTextSplitter

from app.core.log import logger
from app.entities.skill import Skill, SkillKnowledge
from app.repositories.mysql.skill_mysql_repository import SkillMySQLRepository
from app.repositories.qdrant.skill_knowledge_qdrant_repository import SkillKnowledgeQdrantRepository


class SkillService:
    """技能知识库服务。"""

    def __init__(
        self,
        skill_mysql_repository: SkillMySQLRepository,
        skill_knowledge_qdrant_repository: SkillKnowledgeQdrantRepository,
        embedding_client: OpenAIEmbeddings
    ):
        self.skill_mysql_repository = skill_mysql_repository
        self.skill_knowledge_qdrant_repository = skill_knowledge_qdrant_repository
        self.embedding_client = embedding_client

        # 按 Markdown 标题层级（H1/H2/H3）切分，每段保留所属标题作为上下文前缀
        self.md_header_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "Header 1"),
                ("##", "Header 2"),
                ("###", "Header 3"),
            ]
        )
        # 对超长段落进行递归二次切分，chunk_overlap=50 保持相邻分片间的上下文连贯
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=50
        )

    async def list_skills(self) -> List[Skill]:
        """获取所有技能列表，按创建时间倒序排列。"""
        return await self.skill_mysql_repository.list_skills()

    async def get_skill_by_id(self, skill_id: str) -> Optional[Skill]:
        """根据 ID 查询单个技能。

        Args:
            skill_id: 技能唯一标识。

        Returns:
            技能实体，不存在时返回 None。
        """
        return await self.skill_mysql_repository.get_skill_by_id(skill_id)

    async def list_knowledge(self, skill_id: str) -> List[SkillKnowledge]:
        """获取指定技能下的所有向量知识分片，主要用于前端预览。

        Args:
            skill_id: 技能唯一标识。

        Returns:
            该技能下的全部知识分片列表（不含向量值，仅含 content 和 metadata）。
        """
        return await self.skill_knowledge_qdrant_repository.list_by_skill_id(skill_id)

    async def search_knowledge(
        self,
        query: str,
        skill_id: Optional[str] = None,
        limit: int = 5
    ) -> List[SkillKnowledge]:
        """对技能知识库执行向量语义检索。

        将 query 文本通过 Embedding 模型转化为向量，在 Qdrant 中进行近邻搜索。
        可选择限定只在某个技能范围内检索。

        Args:
            query: 自然语言查询文本。
            skill_id: 可选，限定检索范围为指定技能。为 None 时全库检索。
            limit: 返回的最大分片数量，默认 5。

        Returns:
            按相似度倒序排列的知识分片列表，每条分片包含 score 字段。
        """
        embedding = await self.embedding_client.aembed_query(query)
        return await self.skill_knowledge_qdrant_repository.search(
            embedding=embedding,
            skill_id=skill_id,
            limit=limit
        )

    async def delete_skill(self, skill_id: str) -> None:
        """级联删除技能及其所有关联向量分片。

        删除顺序：先清理 Qdrant 向量（外部引用），再删除 MySQL 主记录。
        若该技能从未导入过知识文档（Qdrant collection 尚不存在），
        delete_by_filter 会提前返回，不影响后续 MySQL 删除。

        Args:
            skill_id: 要删除的技能 ID。
        """
        await self.skill_knowledge_qdrant_repository.delete_by_filter(skill_id)
        await self.skill_mysql_repository.delete_skill(skill_id)
        logger.info(f"[SkillService] 技能已级联删除: skill_id={skill_id}")

    async def import_knowledge(
        self,
        skill_id: Optional[str],
        text: str,
        source: str = "manual",
        user_id: Optional[str] = None
    ) -> str:
        """导入知识文档，完成解析、分片、向量化并持久化到 Qdrant。

        支持两种调用场景：
        - skill_id=None（/upload 接口）：从文档 YAML Frontmatter 解析 title，
          按名称幂等创建或更新 MySQL 技能记录。
        - skill_id 已知（/{skill_id}/knowledge 接口）：向指定技能追加/更新知识，
          同时用文档中的元数据刷新 MySQL 记录（不更改 created_by）。

        幂等性保证：
        - MySQL：按 title 唯一键防止重复；同名技能只做 UPDATE，不新增。
        - Qdrant：写入前先按 (skill_id, source) 删除同来源的旧分片，再全量写入。
          即同一份文件多次上传，向量数据不会累积膨胀。

        分片策略（两阶段）：
        1. MarkdownHeaderTextSplitter：按 H1/H2/H3 标题切分，每段拼接所属标题作前缀。
        2. RecursiveCharacterTextSplitter：对超长段落递归切分（chunk_size=500）。

        每个分片的 metadata 包含：Frontmatter 元数据 + 标题层级信息 + skill_id + source，
        完整保留上下文，提升语义召回效果。

        Args:
            skill_id: 指定技能 ID。传 None 时从 Frontmatter 的 title 自动推断。
            text: 完整的 Markdown 文档内容（须含 YAML Frontmatter）。
            source: 来源标识，通常为文件名（如 "active_user.md"），
                    用于幂等删除同来源的旧向量分片。
            user_id: 操作人 ID，写入 MySQL 的 created_by / updated_by 字段。

        Returns:
            目标技能的 skill_id（新建或已有记录的 ID）。

        Raises:
            ValueError: Frontmatter 格式非法，或 title 字段缺失。
        """
        # ── Step 1: 解析 Markdown Frontmatter ─────────────────────────────────
        # 使用浅拷贝隔离原始解析对象，避免后续注入 skill_id/source 污染 post.metadata
        try:
            post = frontmatter.loads(text)
        except Exception as e:
            raise ValueError(f"Markdown 解析失败，请检查 YAML Frontmatter 格式: {e}")

        content = post.content
        doc_metadata = dict(post.metadata)  # 浅拷贝，后续修改不影响原始解析结果

        # ── Step 2: MySQL Upsert（按名称幂等创建/更新技能记录）──────────────────
        target_skill_id = await self._upsert_skill_from_metadata(doc_metadata, skill_id, user_id)

        # ── Step 3: Qdrant 幂等清理（删除同 skill_id + source 的旧分片）──────────
        # ensure_collection 在 collection 已存在时为空操作，可安全重复调用
        await self.skill_knowledge_qdrant_repository.ensure_collection()
        await self.skill_knowledge_qdrant_repository.delete_by_filter(target_skill_id, source)

        # ── Step 4: 文本切分 ───────────────────────────────────────────────────
        chunks = self._split_content(content, doc_metadata, target_skill_id, source)
        if not chunks:
            logger.warning(
                f"[SkillService] 文档分片为空，跳过向量写入: "
                f"skill_id={target_skill_id}, source={source}"
            )
            return target_skill_id

        # ── Step 5: 批量向量化 ─────────────────────────────────────────────────
        embeddings = await self.embedding_client.aembed_documents(
            [chunk["content"] for chunk in chunks]
        )

        # ── Step 6: 构造 SkillKnowledge 实体并批量写入 Qdrant ───────────────────
        knowledge_list = [
            SkillKnowledge(
                id=str(uuid.uuid4()),
                skill_id=target_skill_id,
                content=chunk["content"],
                metadata=chunk["metadata"]
            )
            for chunk in chunks
        ]
        await self.skill_knowledge_qdrant_repository.upsert(
            ids=[k.id for k in knowledge_list],
            embeddings=embeddings,
            payloads=knowledge_list
        )

        logger.info(
            f"[SkillService] 知识导入完成: skill_id={target_skill_id}, "
            f"source={source}, chunks={len(knowledge_list)}"
        )
        return target_skill_id

    async def _upsert_skill_from_metadata(
        self,
        metadata: dict,
        skill_id: Optional[str],
        user_id: Optional[str]
    ) -> str:
        """根据文档元数据在 MySQL 中幂等地创建或更新 Skill 记录。

        三条 Upsert 分支：
        1. skill_id 已知 → 直接按 ID 更新；skill_id 不存在时 update_skill 抛 ValueError。
        2. skill_id=None 且同名记录已存在 → 按已有 ID 更新，保留原始 created_by。
        3. skill_id=None 且同名记录不存在 → 生成新 UUID，INSERT 新记录。

        Args:
            metadata: 从 Frontmatter 解析出的元数据字典（调用方传入的浅拷贝）。
            skill_id: 调用方显式指定的技能 ID，可为 None。
            user_id: 操作人 ID。

        Returns:
            最终操作的技能 skill_id。

        Raises:
            ValueError: metadata 中缺少 title 字段；或指定的 skill_id 在 DB 中不存在。
        """
        name = metadata.get("title")
        if not name:
            raise ValueError("Markdown 文档元数据中缺少必填字段: title")

        description = metadata.get("description") or "从文件导入"
        category    = metadata.get("category")
        tags        = metadata.get("tags") if isinstance(metadata.get("tags"), list) else None
        author      = metadata.get("author")
        version     = metadata.get("version")

        # 分支 1：skill_id 已知，直接按 ID 更新
        if skill_id:
            await self.skill_mysql_repository.update_skill(
                skill_id=skill_id,
                name=name,
                description=description,
                category=category,
                tags=tags,
                author=author,
                version=version,
                updated_by=user_id
            )
            logger.info(f"[SkillService] MySQL 技能已更新（按 ID）: skill_id={skill_id}, name={name}")
            return skill_id

        # 分支 2 & 3：按名称查找，决定更新还是新建
        existing = await self.skill_mysql_repository.get_skill_by_name(name)

        if existing:
            # 分支 2：同名技能已存在，刷新元数据，保留原始 created_by 不覆盖
            await self.skill_mysql_repository.update_skill(
                skill_id=existing.id,
                name=name,
                description=description,
                category=category,
                tags=tags,
                author=author,
                version=version,
                updated_by=user_id
            )
            logger.info(f"[SkillService] MySQL 技能已更新（按名称）: skill_id={existing.id}, name={name}")
            return existing.id

        # 分支 3：全新技能，生成 UUID 并插入
        new_skill = Skill(
            id=str(uuid.uuid4()),
            name=name,
            description=description,
            category=category,
            tags=tags,
            author=author,
            version=version,
            created_by=user_id,
            updated_by=user_id
        )
        await self.skill_mysql_repository.save_skill(new_skill)
        logger.info(f"[SkillService] MySQL 技能已创建: skill_id={new_skill.id}, name={name}")
        return new_skill.id

    def _split_content(
        self,
        content: str,
        doc_metadata: dict,
        skill_id: str,
        source: str
    ) -> list[dict]:
        """将 Markdown 正文切分为带元数据的文本块列表。

        切分策略（两阶段）：
        1. MarkdownHeaderTextSplitter：按 H1/H2/H3 标题切分，每段保留所属标题
           层级信息，并将标题文本拼接到正文前作为上下文前缀，提升召回相关性。
        2. RecursiveCharacterTextSplitter：对超过 chunk_size=500 的段落递归切分，
           相邻分片保留 50 字符重叠，防止语义断裂。

        每个 chunk 的 metadata 结构：
        {
            **doc_metadata,       # Frontmatter 元数据（title/category/tags 等）
            **section.metadata,   # 标题层级信息（Header 1/Header 2/Header 3）
            "skill_id": skill_id, # 所属技能 ID（供 Qdrant filter 使用）
            "source": source,     # 来源标识（供幂等删除使用）
        }

        Args:
            content: Markdown 正文（frontmatter.loads 后的 post.content，不含 Frontmatter）。
            doc_metadata: Frontmatter 元数据的浅拷贝（不含 skill_id/source，由本方法注入）。
            skill_id: 所属技能 ID。
            source: 来源标识（通常为文件名）。

        Returns:
            chunk 字典列表，每项含 "content"（str）和 "metadata"（dict）两个键。
            若文档正文为空或切分后全为空段落，则返回空列表。
        """
        # 将 skill_id 和 source 注入到基础元数据，每个分片都会携带
        base_metadata = {**doc_metadata, "skill_id": skill_id, "source": source}

        sections = self.md_header_splitter.split_text(content)
        chunks = []

        for section in sections:
            # 将标题层级文本拼接到正文前，让每个分片即使脱离上下文也能表意完整
            header_prefix = " ".join(section.metadata.values())
            section_text = (
                f"{header_prefix}\n{section.page_content}".strip()
                if header_prefix
                else section.page_content.strip()
            )

            if not section_text:
                continue

            # 超长段落递归切分；短段落 split_text 直接返回单元素列表
            for sub_chunk in self.text_splitter.split_text(section_text):
                chunks.append({
                    "content": sub_chunk,
                    "metadata": {**base_metadata, **section.metadata}
                })

        return chunks
