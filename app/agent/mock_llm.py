"""沙箱离线兜底大模型（LLM_PROVIDER=mock）。

平台 run/build 沙箱没有公网出口，内网大模型网关（如 t.100credit.cn）在拿到
网关评审白名单之前不可达，Text2SQL 链路会因为模型调用失败而中断。这个模块提供
一个**不发起任何网络请求**的确定性模型：按本项目 prompt 模板的类型返回结构化
结果，让「召回 → 过滤 → 生成 SQL → 校验 → 执行 → 作答」整条链路在沙箱里可跑通。

它不是模型替代品，语义质量远低于真实大模型：只在 PoC/联调场景使用，拿到可用的
内网模型网关后把 ``LLM_PROVIDER`` 切回 ``openai`` 即可（``app/agent/llm.py``）。
"""

import json
import re

import jieba.analyse
import yaml
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

_CHAT_WORDS = (
    "你好", "您好", "你是谁", "自我介绍", "介绍一下", "你能做什么", "能做什么", "hi", "hello",
    # 系统能力 / 元数据类问题不是数据查询，真实模型也应走 chat 直答
    "有哪些表", "有那些表", "有哪些字段", "有哪些数据", "权限", "怎么用", "如何使用", "帮助",
)
_SQL_WORDS = (
    "查询", "统计", "分析", "报表", "指标", "多少", "数量", "趋势", "对比", "排名", "明细",
)
_COUNT_WORDS = ("多少", "数量", "总数", "个数", "条数", "count", "COUNT")
_DEFAULT_CHAT_ANSWER = (
    "我是提数助手：你把提数需求写清楚（涉及的表、口径、关联字段、筛选条件、目标路径），"
    "我会生成 SQL 并执行，把结果写成 CSV 到指定路径；"
    "也支持上传样本 CSV 建表后按需求关联数仓表提取数据。"
    "需求不明确时我会先反问确认。"
)
_CAPABILITY_CHAT_ANSWER = (
    "我负责把自然语言问题转成 SQL 并查询数仓。"
    "你被授权访问的数据表清单、以及字段级屏蔽项，请在「权限管理」页面查看（该页面仅管理员可见），"
    "或者找管理员为你开通相应数据表的权限。"
)
_VAGUE_QUERY_PATTERN = re.compile(
    r"^(帮我|请|麻烦|帮忙)?\s*(查|查询|统计|看|看一下|分析|导出|提数|取数)"
    r"(一下|下)?(数据|数|结果|情况)?[。？?！!]*$"
)
_VAGUE_CLARIFY_ANSWER = (
    "这个问题还需要补充一点信息我才能生成 SQL：你想看哪张表、哪个指标，"
    "以及时间范围或筛选条件是什么？例如：统计某张表在最近一个月按 cell 的记录数。"
)


def _section_after_last(text: str, start: str, end: str | None = None) -> str:
    """取 ``start`` 最后一次出现之后、``end`` 第一次出现之前的内容。"""
    index = text.rfind(start)
    if index == -1:
        return ""
    part = text[index + len(start):]
    if end is not None:
        end_index = part.find(end)
        if end_index != -1:
            part = part[:end_index]
    return part.strip()


def _parse_yaml(text: str):
    """把 prompt 里嵌入的 yaml 片段解析成对象，失败时返回 None。"""
    if not text:
        return None
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        return None


def _keywords(query: str) -> list[str]:
    """用分词结果扩展检索关键词（对齐 extract_keywords 节点的词性过滤）。"""
    tags = jieba.analyse.extract_tags(str(query or ""))
    return list({*tags, str(query or "").strip()} - {""})


def _sql_tables(sql: str) -> set[str]:
    """抽取 SQL 里 FROM/JOIN 引用的表名（去掉库名前缀与反引号）。"""
    found: set[str] = set()
    for raw in re.findall(r"(?:from|join)\s+([`\"A-Za-z0-9_.\[\]]+)", sql, flags=re.IGNORECASE):
        name = raw.split(".")[-1].strip("`\"[]").lower()
        if name:
            found.add(name)
    return found


def _overlap_score(query: str, text: str) -> int:
    """问题与候选文本的关键词重合度（mock 用它做最朴素的相似度排序）。

    中文按 jieba 分词后再比对：整句当一个 token 时中文查询几乎永远匹配不上，
    会让指标/表的排序退化成“永远取第一个”。
    """
    tokens = {
        word.strip()
        for word in jieba.lcut(str(query or ""))
        if len(word.strip()) > 1
    }
    haystack = str(text or "")
    return sum(1 for token in tokens if token and token in haystack)


def _pick_metric(metric_infos, query: str):
    """挑与问题最相关的指标（按名称/别名/说明的词面重合度）。"""
    best, best_score = None, 0
    for metric in metric_infos or []:
        if not isinstance(metric, dict):
            continue
        text = " ".join([
            str(metric.get("name") or ""),
            str(metric.get("description") or ""),
            " ".join(str(alias) for alias in (metric.get("alias") or [])),
        ])
        score = _overlap_score(query, text)
        if score > best_score:
            best, best_score = metric, score
    return best if best_score > 0 else None


def _synthesize_sql(table_infos, metric_infos, query: str) -> str:
    """按候选表/指标拼一条最小可执行 SQL（指标示例优先，其次是最简 SELECT）。"""
    tables = [t for t in (table_infos or []) if isinstance(t, dict) and t.get("name")]
    if not tables:
        return "SELECT 1"

    table_names = {str(t["name"]).split(".")[-1].lower() for t in tables}
    # 只复用“与问题最相关”的指标示例，避免任何问题都命中同一个指标
    metric = _pick_metric(metric_infos, query)
    for example in (metric or {}).get("sql_examples") or []:
        sql = str(example).strip().rstrip(";").strip()
        # 只复用引用了当前候选表的示例，避免引用不在上下文里的原始数仓表
        if sql and _sql_tables(sql) and _sql_tables(sql) <= table_names:
            return sql

    # 没有命中指标时，挑与问题词面最相关的候选表
    best_table = max(
        tables,
        key=lambda t: _overlap_score(query, str(t.get("name") or "") + " " + str(t.get("description") or "")),
    )
    table = str(best_table["name"])
    columns = [
        str(c["name"]) for c in (best_table.get("columns") or [])
        if isinstance(c, dict) and c.get("name")
    ]
    if any(word in query for word in _COUNT_WORDS):
        return f"SELECT COUNT(*) AS `结果数量` FROM `{table}`"
    if not columns:
        return f"SELECT * FROM `{table}` LIMIT 10"
    # 优先展示与问题词面重合的列，其余按原顺序补足
    ranked = sorted(columns, key=lambda name: _overlap_score(query, name), reverse=True)
    listed = "`, `".join(ranked[:6])
    return f"SELECT `{listed}` FROM `{table}` LIMIT 10"


def _answer_sql_result(prompt: str) -> str:
    """把 SQL 结果拼成一句中文回复。"""
    # 新版模板在“SQL执行结果”和“回复”之间多了“结果行数”“导出说明”，先用它们截断
    if "结果行数：" in prompt:
        result_text = _section_after_last(prompt, "SQL执行结果：", "结果行数：")
    elif "导出说明：" in prompt:
        result_text = _section_after_last(prompt, "SQL执行结果：", "导出说明：")
    else:
        result_text = _section_after_last(prompt, "SQL执行结果：", "回复：")
    try:
        rows = json.loads(result_text)
    except (json.JSONDecodeError, ValueError):
        return "已执行查询，但结果解析失败，请查看接口返回的 sql_result 字段。"
    if not isinstance(rows, list) or not rows:
        return "未查询到符合条件的数据。"
    first = rows[0] if isinstance(rows[0], dict) else {}
    detail = "；".join(f"{key}={value}" for key, value in list(first.items())[:5])
    if len(rows) == 1:
        return f"查询到 1 行结果：{detail}。"
    return f"共查询到 {len(rows)} 行结果，首行为 {detail}。"


def respond(prompt: str) -> str:
    """按 prompt 模板类型分派，返回该节点期望的输出格式。"""
    if "请求分类器" in prompt:
        query = _section_after_last(prompt, "用户输入：")
        if _VAGUE_QUERY_PATTERN.match(query.strip()):
            return json.dumps(
                {
                    "intent_type": "clarify",
                    "direct_answer": "",
                    "clarify_question": _VAGUE_CLARIFY_ANSWER,
                },
                ensure_ascii=False,
            )
        asked_capability = any(word in query for word in ("有哪些表", "有那些表", "有哪些字段", "有哪些数据", "权限"))
        is_chat = (
            len(query) <= 20
            and not any(ch.isdigit() for ch in query)
            and any(word in query for word in _CHAT_WORDS)
            and not any(word in query for word in _SQL_WORDS)
        )
        # 系统能力/权限类问题即使带着"查询"字样也不算数据查询
        is_chat = is_chat or (asked_capability and not any(word in query for word in _COUNT_WORDS))
        if is_chat:
            answer = _CAPABILITY_CHAT_ANSWER if asked_capability else _DEFAULT_CHAT_ANSWER
            return json.dumps(
                {"intent_type": "chat", "direct_answer": answer, "clarify_question": ""},
                ensure_ascii=False,
            )
        return json.dumps({"intent_type": "sql", "direct_answer": ""}, ensure_ascii=False)

    if "数据分析对话改写助手" in prompt:
        # 离线场景不做指代消解：原样返回当前输入
        return _section_after_last(prompt, "当前用户输入：", "改写结果：").splitlines()[-1].strip()

    if "样本提数专家" in prompt:
        # 离线兜底：用样本表与需求里最先出现的表，按同名字段做 INNER JOIN
        sample_table = _section_after_last(prompt, "表名：", "行数：").strip()
        columns_text = _section_after_last(
            prompt, "字段（CSV 列名 → 表字段名）：", "【可用数仓表】"
        )
        table_infos = _parse_yaml(_section_after_last(prompt, "【可用数仓表】", "【用户需求】"))
        requirement = _section_after_last(
            prompt, "【用户需求】", "【上一次尝试（可为空）】"
        )
        sample_columns = [
            line.split("→")[-1].strip()
            for line in columns_text.splitlines()
            if "→" in line
        ]
        target_table, join_column = "", ""
        for table in table_infos or []:
            name = str(table.get("name") or "")
            if name and name in requirement:
                for column in table.get("columns") or []:
                    column_name = str(column.get("name") or "")
                    if column_name in sample_columns:
                        target_table, join_column = name, column_name
                        break
                if target_table:
                    break
        if not target_table:
            return (
                "CLARIFY: 无法确定要关联哪张目标表，请说明目标表名与关联字段"
                f"（样本字段：{'、'.join(sample_columns)}）。"
            )
        target_columns = next(
            (
                [str(column.get("name") or "") for column in (table.get("columns") or [])]
                for table in table_infos or []
                if str(table.get("name") or "") == target_table
            ),
            [],
        )
        mentioned_missing = [
            name for name in sample_columns if name in requirement and name not in target_columns
        ]
        if not join_column or mentioned_missing:
            missing = mentioned_missing[0] if mentioned_missing else "与样本同名的字段"
            return (
                f"CLARIFY: {target_table} 没有 `{missing}` 字段，不能直接按它关联；"
                f"{target_table} 现有字段：{'、'.join(target_columns)}。"
                "请说明应该用哪个字段关联。"
            )
        if not sample_table:
            return "SELECT 1"
        return (
            f"SELECT s.*, t.* FROM `{sample_table}` s "
            f"INNER JOIN `{target_table}` t "
            f"ON s.`{join_column}` = t.`{join_column}` LIMIT 2000"
        )

    if "数据表字段推断专家" in prompt or "指标语义扩展专家" in prompt or "业务语义解析专家" in prompt:
        query = _section_after_last(prompt, "用户问题：", "输出：")
        return json.dumps(_keywords(query), ensure_ascii=False)

    if "指标筛选与查询规划专家" in prompt:
        metric_infos = _parse_yaml(_section_after_last(prompt, "候选指标信息：", "输出："))
        names = [str(m["name"]) for m in metric_infos or [] if isinstance(m, dict) and m.get("name")]
        return json.dumps(names, ensure_ascii=False)

    if "查询规划专家" in prompt:
        table_infos = _parse_yaml(_section_after_last(prompt, "候选表及字段信息：", "输出："))
        selected = {
            str(t["name"]): [str(c["name"]) for c in (t.get("columns") or []) if isinstance(c, dict)]
            for t in table_infos or [] if isinstance(t, dict) and t.get("name")
        }
        return json.dumps(selected, ensure_ascii=False)

    if "可选技能列表" in prompt:
        # 离线场景不选任何技能，避免未经模型判断就引入业务口径
        return "[]"

    if "SQL 调试专家" in prompt:
        table_infos = _parse_yaml(_section_after_last(prompt, "可用数据表信息如下：", "可参考的指标信息如下："))
        metric_infos = _parse_yaml(_section_after_last(prompt, "可参考的指标信息如下：", "当前的时间信息如下："))
        query = _section_after_last(prompt, "原始用户查询如下：", "待纠正的 SQL 如下：")
        previous = _section_after_last(prompt, "待纠正的 SQL 如下：", "SQL 执行错误信息如下：").splitlines()
        sql = _synthesize_sql(table_infos, metric_infos, query)
        if "SELECT 1" == sql and previous:
            return previous[-1].strip()
        return sql

    if "资深的数据库专家和数据分析师" in prompt:
        table_infos = _parse_yaml(_section_after_last(prompt, "可用数据表信息如下：", "可参考的指标信息如下："))
        metric_infos = _parse_yaml(_section_after_last(prompt, "可参考的指标信息如下：", "当前的时间信息如下："))
        query = _section_after_last(prompt, "用户查询如下：", "输出：")
        return _synthesize_sql(table_infos, metric_infos, query)

    if "请根据用户问题、生成的SQL以及SQL执行结果" in prompt:
        return _answer_sql_result(prompt)

    return ""


def _prompt_text(messages: list[BaseMessage]) -> str:
    """取最后一条消息的文本内容（PromptTemplate 渲染结果）。"""
    for message in reversed(messages):
        content = message.content
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            texts = [item.get("text", "") for item in content if isinstance(item, dict)]
            if texts:
                return "".join(texts)
    return ""


class MockChatModel(BaseChatModel):
    """不联网的确定性聊天模型，接口与真实 ChatModel 一致。"""

    @property
    def _llm_type(self) -> str:
        return "acip-mock"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        text = respond(_prompt_text(messages))
        message = AIMessage(content=text)
        return ChatResult(generations=[ChatGeneration(message=message)])
