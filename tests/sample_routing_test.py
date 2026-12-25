"""页面挂着样本时，与样本无关的提问应回退到普通 Text2SQL。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.entities.table_info import TableInfo
from app.services.sample_import_service import SampleTable, requirement_needs_sample


SAMPLE = SampleTable(
    table_name="sample_demo",
    column_map=[("swift_number", "swift_number")],
    row_count=1,
)
API = TableInfo(
    id="t-api",
    name="apicode_224_20261123_result_01",
    role="fact",
    description="流水样本表",
)
A69 = TableInfo(
    id="t-a69", name="a69_add_20261209", role="fact", description="A69离线数据"
)
TABLES = [API, A69]


class SampleRoutingTest(unittest.TestCase):
    def test_plain_table_request_skips_sample(self):
        needs = requirement_needs_sample(
            "流水样本表输出10条数据我看一下", SAMPLE, TABLES
        )

        self.assertFalse(needs)

    def test_explicit_join_with_sample_stays(self):
        needs = requirement_needs_sample(
            "用样本的swift_number关联apicode_224_20261123_result_01的swift_number",
            SAMPLE,
            TABLES,
        )

        self.assertTrue(needs)

    def test_chinese_wording_with_sample_stays(self):
        needs = requirement_needs_sample(
            "我需要提取样本里的流水号对应a69的数据", SAMPLE, TABLES
        )

        self.assertTrue(needs)

    def test_hints_force_sample_path(self):
        needs = requirement_needs_sample(
            "流水样本表输出10条数据", SAMPLE, TABLES, has_hints=True
        )

        self.assertTrue(needs)


if __name__ == "__main__":
    unittest.main()
