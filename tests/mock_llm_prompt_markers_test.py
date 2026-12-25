"""离线兜底模型与 prompt 模板的联动自检（纯标准库，矩阵 python 下即可运行）。

``app/agent/mock_llm.py`` 靠 prompt 模板里的特征串分派节点输出；模板一旦改动，
特征串可能失效并让链路静默退化。这个测试把两者锁在一起：mock 用到的每个特征串
必须能在 ``prompts/*.prompt`` 里找到。
"""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MOCK_LLM = ROOT / "app" / "agent" / "mock_llm.py"
PROMPTS_DIR = ROOT / "prompts"

# mock_llm.py 里形如 `if "特征串" in prompt:` 的分派条件
DISPATCH_RE = re.compile(r'^\s*if\s+"([^"]+)"\s+in\s+prompt:', re.MULTILINE)


class MockLlmPromptMarkerTest(unittest.TestCase):
    def setUp(self):
        self.prompt_texts = [
            path.read_text(encoding="utf-8") for path in PROMPTS_DIR.glob("*.prompt")
        ]

    def test_dispatch_markers_exist_in_prompts(self):
        markers = DISPATCH_RE.findall(MOCK_LLM.read_text(encoding="utf-8"))
        self.assertTrue(markers, "未在 mock_llm.py 中找到任何分派特征串")
        for marker in markers:
            with self.subTest(marker=marker):
                self.assertTrue(
                    any(marker in text for text in self.prompt_texts),
                    f"特征串 {marker!r} 在任何 prompt 模板里都不存在，分派会失效",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
