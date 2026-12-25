from typing import TypedDict

from langchain_openai import OpenAIEmbeddings

from app.repositories.es.value_es_repository import ValueESRepository
from app.repositories.warehouse.dw_repository import DWRepository
from app.repositories.mysql.meta_mysql_repository import MetaMySQLRepository
from app.repositories.mysql.permission_mysql_repository import PermissionMySQLRepository
from app.repositories.mysql.skill_mysql_repository import SkillMySQLRepository
from app.repositories.qdrant.column_qdrant_repository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository
from app.repositories.qdrant.skill_knowledge_qdrant_repository import SkillKnowledgeQdrantRepository


class DataAgentContext(TypedDict):
    user_id: str
    embedding_client: OpenAIEmbeddings
    column_qdrant_repository: ColumnQdrantRepository
    value_es_repository: ValueESRepository
    metric_qdrant_repository: MetricQdrantRepository
    skill_knowledge_qdrant_repository: SkillKnowledgeQdrantRepository
    meta_mysql_repository: MetaMySQLRepository
    skill_mysql_repository: SkillMySQLRepository
    permission_mysql_repository: PermissionMySQLRepository
    dw_repository: DWRepository
