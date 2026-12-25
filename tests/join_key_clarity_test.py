"""关联字段不唯一且用户未指定时必须反问。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.nodes.check_clarity import _join_key_question, _shared_columns


TABLES = [
    {
        "name": "apicode_224_20261123_result_01",
        "columns": [{"name": "cell"}, {"name": "cus_num"}, {"name": "user_date"}, {"name": "swift_number"}],
    },
    {
        "name": "a69_add_20261209",
        "columns": [{"name": "cell"}, {"name": "cus_num"}, {"name": "user_date"}, {"name": "score"}],
    },
]


class JoinKeyClarityTest(unittest.TestCase):
    def test_shared_columns_detected(self):
        self.assertEqual(_shared_columns(TABLES), ["cell", "cus_num", "user_date"])

    def test_question_lists_real_columns(self):
        question = _join_key_question(["cell", "cus_num", "user_date"])

        self.assertIn("cell", question)
        self.assertIn("user_date", question)
        self.assertIn("请指定关联字段", question)


if __name__ == "__main__":
    unittest.main()
