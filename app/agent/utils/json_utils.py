"""LLM JSON 输出解析工具。

这个模块统一处理模型返回 JSON 时常见的不规范格式，例如：
- 外层包裹 ```json 代码块
- JSON 前后混入解释文本
- 行首混入噪声字符
"""

import json
import re
from typing import Any


def _extract_json_candidate(text: str) -> str:
    """从模型输出中提取最可能的 JSON 片段。"""
    text = text.strip()
    fence_pattern = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)
    fence_match = fence_pattern.search(text)
    if fence_match:
        text = fence_match.group(1).strip()

    start_positions = [pos for pos in (text.find("["), text.find("{")) if pos != -1]
    if not start_positions:
        return text

    start = min(start_positions)
    end_array = text.rfind("]")
    end_object = text.rfind("}")
    end = max(end_array, end_object)
    if end == -1 or end < start:
        return text[start:]
    return text[start: end + 1]


def _sanitize_json_text(text: str) -> str:
    """对提取出的 JSON 文本做最小清洗，移除明显噪声。"""
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("!"):
            line = line.replace("!", "", 1)
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


def parse_json_output(text: str) -> Any:
    """解析任意 JSON 候选文本，返回 Python 对象。"""
    candidate = _extract_json_candidate(text)
    candidate = _sanitize_json_text(candidate)
    return json.loads(candidate)


def parse_json_string_list(text: str) -> list[str]:
    """把模型输出解析为字符串数组。"""
    parsed = parse_json_output(text)
    if isinstance(parsed, list):
        return [str(item) for item in parsed]
    raise ValueError("模型输出不是 JSON 数组")


def parse_json_object(text: str) -> dict[str, Any]:
    """把模型输出解析为 JSON 对象。"""
    parsed = parse_json_output(text)
    if isinstance(parsed, dict):
        return parsed
    raise ValueError("模型输出不是 JSON 对象")
