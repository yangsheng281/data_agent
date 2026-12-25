"""配置占位符自检（纯标准库，矩阵 python 下即可运行）。

校验 conf/app_config.yaml 中所有连接字段都是 ``${oc.env:...}`` 占位符，
且不出现明文口令 —— 对应 acip-skills 硬原则“明文 secret 不进 git”。
"""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "conf" / "app_config.yaml"

PLACEHOLDER_KEYS = ("password", "api_key", "endpoints", "url", "base_url")
_KEY_RE = re.compile(r"\s*(" + "|".join(PLACEHOLDER_KEYS) + r"):\s*(.*)$")


class ConfigPlaceholderTest(unittest.TestCase):
    def setUp(self):
        self.lines = CONFIG.read_text(encoding="utf-8").splitlines()

    def test_connection_fields_use_env_placeholders(self):
        for number, line in enumerate(self.lines, start=1):
            match = _KEY_RE.match(line)
            if match is None:
                continue
            key, value = match.group(1), match.group(2).strip()
            with self.subTest(line=number, key=key):
                self.assertIn(
                    "${oc.env:",
                    value,
                    f"第 {number} 行的 {key} 必须是环境变量占位符，实际为 {value!r}",
                )

    def test_no_plaintext_password(self):
        offenders = [
            line
            for line in self.lines
            if re.match(r"\s*password:\s*", line) and "oc.env" not in line
        ]
        self.assertEqual(offenders, [], f"发现明文口令字段: {offenders}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
