"""Qdrant 点 ID 与共享集合辅助。

平台 qdrant 只授予 scope 集合（``QDRANT_COLLECTIONS``）的读写权限，且 Qdrant
本身只接受整数或 UUID 形式的点 ID。为了让三个向量仓储共用一个集合，这里统一：

- ``point_id``：把业务字符串键（如 ``demo_orders.amount``）映射成稳定的 UUID5；
- ``kind_filter``：写入时在 payload 上打 ``kind`` 标记，检索时按标记过滤，
  避免不同仓储的向量互相污染。
"""

import uuid

from qdrant_client.models import FieldCondition, Filter, MatchValue


KIND_FIELD = "kind"

_NAMESPACE = uuid.UUID("5f2c8b8e-6f4f-4a2e-9c0d-1a4b6e2d8f31")


def point_id(business_id: str) -> str:
    """把业务 ID 映射成 Qdrant 可接受的稳定 UUID。"""
    return str(uuid.uuid5(_NAMESPACE, str(business_id)))


def kind_filter(kind: str, extra: list | None = None) -> Filter:
    """构造按 ``kind`` 过滤的查询条件，可叠加其它 must 条件。"""
    must = [FieldCondition(key=KIND_FIELD, match=MatchValue(value=kind))]
    if extra:
        must.extend(extra)
    return Filter(must=must)
