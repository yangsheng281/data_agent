"""反问文案里不允许出现元数据中不存在的表。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.utils.table_listing import sanitize_clarify_question


TABLES = ["a69_add_20261209", "apicode_224_20261123_result_01"]


class ClarifySanitizeTest(unittest.TestCase):
    def test_fake_tables_are_replaced(self):
        question = (
            "您是想把 swift_number 关联到哪张表或哪个指标上？"
            "例如：关联到订单表、关联到客户表，还是关联到流水表？"
        )

        cleaned = sanitize_clarify_question(question, TABLES, "swift_number 关联")

        self.assertNotIn("订单表", cleaned)
        self.assertNotIn("客户表", cleaned)
        self.assertIn("a69_add_20261209", cleaned)

    def test_real_table_question_kept(self):
        question = "要把 swift_number 关联到 apicode_224_20261123_result_01 表吗？"

        cleaned = sanitize_clarify_question(question, TABLES, "swift_number 关联")

        self.assertEqual(cleaned, question)

    def test_generic_wording_kept(self):
        question = "你想查哪张表？给我表名或指标名就行。"

        cleaned = sanitize_clarify_question(question, TABLES, "帮我查一下")

        self.assertEqual(cleaned, question)


if __name__ == "__main__":
    unittest.main()
