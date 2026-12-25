"""LLM 文本清洗工具。

这个模块主要处理两类文本：
- 追问改写结果
- SQL 生成/纠错结果
"""

import re


def sanitize_rewritten_query(text: str, fallback: str) -> str:
    """清洗追问改写结果，尽量保留最终有效问题。"""
    cleaned = text.strip()
    if not cleaned:
        return fallback

    cleaned = cleaned.replace("```", "").strip()
    if "正确的改写应为：" in cleaned:
        cleaned = cleaned.split("正确的改写应为：")[-1].strip()
    if "改写结果：" in cleaned:
        cleaned = cleaned.split("改写结果：")[-1].strip()

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    if lines:
        cleaned = lines[-1]

    cleaned = cleaned.strip("\"' ")
    cleaned = re.sub(r"[!！?？]+", "", cleaned).strip()
    return cleaned or fallback


def sanitize_sql_text(text: str) -> str:
    """清洗模型输出的 SQL 文本，移除代码块和结尾分号。"""
    cleaned = text.strip()
    if not cleaned:
        return cleaned

    fence_match = re.search(r"```(?:sql)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    lines = [line.rstrip() for line in cleaned.splitlines() if line.strip()]
    cleaned = "\n".join(lines).strip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].rstrip()
    return cleaned
