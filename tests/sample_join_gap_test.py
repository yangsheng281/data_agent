"""样本提数：用户点名字段在目标表不存在时必须反问，不能猜关联键。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.entities.column_info import ColumnInfo
from app.entities.table_info import TableInfo
from app.services.sample_import_service import SampleTable, detect_join_gap


def _column(name: str, table_id: str, description: str) -> ColumnInfo:
    return ColumnInfo(
        id=f"{table_id}-{name}",
        name=name,
        type="string",
        role="dimension",
        examples=[],
        description=description,
        alias=[],
        table_id=table_id,
    )


A69 = TableInfo(
    id="t-a69", name="a69_add_20261209", role="fact", description="A69离线数据"
)
APICODE = TableInfo(
    id="t-api",
    name="apicode_224_20261123_result_01",
    role="fact",
    description="流水样本表",
)
TABLES = [A69, APICODE]
COLUMNS = [
    _column("cus_num", A69.id, "数据编号-唯一值"),
    _column("cell", A69.id, "手机号"),
    _column("score", A69.id, "评分值"),
    _column("user_date", A69.id, "日期"),
    _column("swift_number", APICODE.id, "流水号"),
    _column("cell", APICODE.id, "手机号"),
]
SAMPLE = SampleTable(
    table_name="sample_demo",
    column_map=[("swift_number", "swift_number")],
    row_count=3,
)


class SampleJoinGapTest(unittest.TestCase):
    def test_missing_join_column_asks_back(self):
        clarify = detect_join_gap(
            "我需要提取样本里的流水号对应a69的数据", SAMPLE, TABLES, COLUMNS
        )

        self.assertIn("a69_add_20261209", clarify)
        self.assertIn("swift_number", clarify)
        self.assertIn("可选方案", clarify)

    def test_explicit_existing_join_column_passes(self):
        clarify = detect_join_gap(
            "用样本中的swift_number字段去关联apicode_224_20261123_result_01表的swift_number字段",
            SAMPLE,
            TABLES,
            COLUMNS,
        )

        self.assertEqual(clarify, "")

    def test_shared_column_passes(self):
        clarify = detect_join_gap(
            "用样本的cell关联a69_add_20261209的cell", SAMPLE, TABLES, COLUMNS
        )

        self.assertEqual(clarify, "")


if __name__ == "__main__":
    unittest.main()
