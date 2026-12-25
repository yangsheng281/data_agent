"""上传样本 CSV：解析、按列名匹配元数据、按值过滤数仓。

流程：
1. 上传 CSV 落盘到 ``EXPORT_DIR/uploads``，返回 token；
2. 用 CSV 列名（含别名/描述/样例值）与元数据里的字段打分，给出候选表字段；
3. 用户确认映射后，用样本值做 ``IN`` 过滤查询，结果可直接导出 CSV。

过滤值全部走参数绑定，表名/字段名只取元数据里的真实值，不拼接用户输入。
"""

from __future__ import annotations

import csv
import io
import json
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from langchain_core.prompts import PromptTemplate

from app.agent.llm import llm
from app.conf.app_config import app_config
from app.core.exceptions import AppException
from app.core.log import logger
from app.entities.column_info import ColumnInfo
from app.entities.table_info import TableInfo
from app.prompt.prompt_loader import load_prompt
from app.repositories.warehouse.dw_repository import DWRepository
from app.services.export_service import save_csv, export_target_from_path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MAX_UPLOAD_BYTES = 6 * 1024 * 1024
MAX_ROWS = 5000
MAX_VALUES = 500
MAX_VALUE_LEN = 200
UPLOAD_TOKEN_PATTERN = re.compile(r"^[0-9a-f]{32}$")
SAMPLE_TABLE_ROW_LIMIT = 2000
SAMPLE_EXTRACT_LIMIT = 2000


@dataclass
class ParsedSample:
    columns: list[str]
    rows: list[dict[str, str]]
    truncated: bool = False


@dataclass
class MatchCandidate:
    table_name: str
    column_name: str
    confidence: float
    reason: str


@dataclass
class ColumnMatch:
    csv_column: str
    candidates: list[MatchCandidate] = field(default_factory=list)


def _decode(raw: bytes) -> str:
    """按常见中文 CSV 编码依次尝试解码。"""
    for encoding in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_csv_bytes(raw: bytes) -> ParsedSample:
    if not raw:
        raise AppException(400, "SAMPLE_EMPTY", "上传的 CSV 内容为空")
    text = _decode(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    raw_rows = list(reader)
    if not raw_rows:
        raise AppException(400, "SAMPLE_NO_HEADER", "CSV 没有表头")

    header = [(cell or "").strip() or f"col_{index + 1}" for index, cell in enumerate(raw_rows[0])]
    seen: dict[str, int] = {}
    columns: list[str] = []
    for name in header:
        count = seen.get(name, 0) + 1
        seen[name] = count
        columns.append(name if count == 1 else f"{name}_{count}")

    rows: list[dict[str, str]] = []
    truncated = False
    for raw_row in raw_rows[1:]:
        if not any((cell or "").strip() for cell in raw_row):
            continue
        item = {
            column: (raw_row[index] if index < len(raw_row) else "").strip()
            for index, column in enumerate(columns)
        }
        rows.append(item)
        if len(rows) >= MAX_ROWS:
            truncated = True
            break

    if not rows:
        raise AppException(400, "SAMPLE_NO_DATA", "CSV 只有表头，没有数据行")
    return ParsedSample(columns=columns, rows=rows, truncated=truncated)


def _upload_dir() -> Path:
    base = Path(app_config.export.dir or "exports")
    if not base.is_absolute():
        base = PROJECT_ROOT / base
    directory = base / "uploads"
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise AppException(
            500, "SAMPLE_UPLOAD_DIR", f"上传目录不可写：{e}"
        ) from e
    return directory


def save_upload(raw: bytes) -> str:
    token = uuid.uuid4().hex
    path = _upload_dir() / f"{token}.csv"
    try:
        path.write_bytes(raw)
    except OSError as e:
        raise AppException(
            500, "SAMPLE_UPLOAD_WRITE", f"保存上传文件失败：{e}"
        ) from e
    return token


def load_upload(token: str) -> ParsedSample:
    if not UPLOAD_TOKEN_PATTERN.match(token or ""):
        raise AppException(400, "SAMPLE_BAD_TOKEN", "上传编号不合法")
    path = _upload_dir() / f"{token}.csv"
    if not path.is_file():
        raise AppException(404, "SAMPLE_NOT_FOUND", "样本文件不存在，请重新上传")
    return parse_csv_bytes(path.read_bytes())


def _norm(text: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", (text or "").lower())


def _score_column(
    csv_column: str, column: ColumnInfo, sample_values: list[str]
) -> tuple[float, str]:
    csv_lower = csv_column.strip().lower()
    csv_norm = _norm(csv_column)
    name_lower = column.name.lower()
    name_norm = _norm(column.name)
    score = 0.0
    reason = ""

    if csv_lower == name_lower:
        score, reason = 1.0, "字段名完全一致"
    elif csv_norm and csv_norm == name_norm:
        score, reason = 0.9, "字段名规范化后一致"
    else:
        aliases = [str(alias) for alias in (column.alias or []) if str(alias).strip()]
        if any(csv_lower == alias.lower() for alias in aliases):
            score, reason = 0.85, "命中字段别名"
        elif csv_norm and csv_norm in {_norm(alias) for alias in aliases}:
            score, reason = 0.8, "别名规范化后一致"
        else:
            description = (column.description or "").lower()
            if csv_norm and (csv_norm in _norm(description) or name_norm in csv_norm):
                score, reason = 0.6, "与字段描述相近"

    examples = {str(value).strip().lower() for value in (column.examples or []) if str(value).strip()}
    if examples and sample_values:
        hits = {value.strip().lower() for value in sample_values[:20] if value.strip()} & examples
        if hits:
            value_score = min(0.95, 0.7 + 0.02 * len(hits))
            if value_score > score:
                score, reason = value_score, f"样例值命中 {len(hits)} 个"
    return score, reason


async def match_columns(
    sample: ParsedSample,
    columns_meta: list[ColumnInfo],
    tables_meta: list[TableInfo],
    allowed_table_ids: set[str] | None,
) -> list[ColumnMatch]:
    """对每个 CSV 列给出 top-3 候选表字段。"""
    table_by_id = {table.id: table for table in tables_meta}
    visible = [
        column
        for column in columns_meta
        if allowed_table_ids is None or column.table_id in allowed_table_ids
    ]

    matches: list[ColumnMatch] = []
    for csv_column in sample.columns:
        sample_values = [row.get(csv_column, "") for row in sample.rows[:50]]
        scored: list[MatchCandidate] = []
        for column in visible:
            table = table_by_id.get(column.table_id)
            if table is None:
                continue
            score, reason = _score_column(csv_column, column, sample_values)
            if score < 0.5:
                continue
            scored.append(
                MatchCandidate(
                    table_name=table.name,
                    column_name=column.name,
                    confidence=round(score, 3),
                    reason=reason,
                )
            )
        scored.sort(key=lambda item: (-item.confidence, item.table_name, item.column_name))
        matches.append(ColumnMatch(csv_column=csv_column, candidates=scored[:3]))
    return matches


def _clean_values(sample: ParsedSample, csv_column: str) -> list[str]:
    values: list[str] = []
    seen: set[str] = set()
    for row in sample.rows:
        value = str(row.get(csv_column, "")).strip()[:MAX_VALUE_LEN]
        if not value or value in seen:
            continue
        seen.add(value)
        values.append(value)
        if len(values) >= MAX_VALUES:
            break
    return values


async def build_and_run_query(
    sample: ParsedSample,
    table_name: str,
    mappings: list[tuple[str, str]],
    table_columns: list[ColumnInfo],
    select_columns: list[str],
    dw_repository: DWRepository,
    limit: int,
) -> tuple[str, list[dict[str, Any]]]:
    """构造 ``SELECT ... WHERE col IN (...)`` 并执行。

    Args:
        mappings: ``(csv_column, column_name)`` 列表，必须都属于 ``table_name``。
    """
    valid_names = {column.name for column in table_columns}
    where_parts: list[str] = []
    params: list[str] = []

    for csv_column, column_name in mappings:
        if column_name not in valid_names:
            raise AppException(
                400, "SAMPLE_COLUMN_UNKNOWN", f"字段 {column_name} 不在表 {table_name} 中"
            )
        values = _clean_values(sample, csv_column)
        if not values:
            continue
        placeholders = ", ".join(["%s"] * len(values))
        where_parts.append(f"`{column_name}` IN ({placeholders})")
        params.extend(values)

    if not where_parts:
        raise AppException(400, "SAMPLE_NO_VALUES", "样本里没有可用于过滤的非空值")
    if not select_columns:
        raise AppException(400, "SAMPLE_NO_COLUMNS", "该表没有可用于展示的字段")

    selected = ", ".join(f"`{name}`" for name in select_columns)
    sql = (
        f"SELECT {selected} FROM `{table_name}` "
        f"WHERE {' AND '.join(where_parts)} LIMIT {int(limit)}"
    )
    rows = await dw_repository.execute_sql_with_params(sql, params)
    logger.info(
        f"样本匹配查询完成: table={table_name} mappings={mappings} "
        f"values={len(params)} rows={len(rows)}"
    )
    return sql, rows


def export_rows(rows: list[dict[str, Any]], export_path: str | None) -> str | None:
    if not rows or not export_path:
        return None
    target = export_target_from_path(export_path)
    if target is None:
        return None
    result = save_csv(rows, "sample_match", target=target)
    return result.saved_path


# --------------------------------------------------------------------------- #
# 样本建表 + 自然语言提数
# --------------------------------------------------------------------------- #
@dataclass
class SampleTable:
    """CSV 落到数仓后的样本表。"""

    table_name: str
    column_map: list[tuple[str, str]]
    row_count: int

    def columns_text(self) -> str:
        return "\n".join(
            f"- {csv_column} → {db_column}"
            for csv_column, db_column in self.column_map
        )


def _safe_ident(raw: str, index: int, used: set[str]) -> str:
    """把 CSV 列名转成合法且唯一的数仓字段名。"""
    cleaned = re.sub(r"[^0-9A-Za-z_]+", "_", (raw or "").strip()).strip("_")
    if not cleaned or not re.match(r"^[A-Za-z_][0-9A-Za-z_]*$", cleaned):
        cleaned = f"col_{index + 1}"
    cleaned = cleaned[:48]
    candidate = cleaned
    suffix = 2
    while candidate.lower() in used:
        candidate = f"{cleaned}_{suffix}"
        suffix += 1
    used.add(candidate.lower())
    return candidate


async def ensure_sample_table(
    sample: ParsedSample, upload_id: str, dw_repository: DWRepository
) -> SampleTable:
    """把上传的 CSV 建成数仓物理表（同一上传编号幂等重建）。"""
    table_name = f"sample_{upload_id[:12]}"
    used: set[str] = set()
    column_map = [
        (csv_column, _safe_ident(csv_column, index, used))
        for index, csv_column in enumerate(sample.columns)
    ]
    db_columns = [db_column for _, db_column in column_map]

    await dw_repository.execute_sql(f"DROP TABLE IF EXISTS `{table_name}`")
    column_defs = ", ".join(f"`{column}` TEXT" for column in db_columns)
    await dw_repository.execute_sql(f"CREATE TABLE `{table_name}` ({column_defs})")

    rows = sample.rows[:SAMPLE_TABLE_ROW_LIMIT]
    batch_size = max(1, 200 // max(1, len(db_columns)))
    insert_columns = ", ".join(f"`{column}`" for column in db_columns)
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        placeholders = "(" + ", ".join(["%s"] * len(db_columns)) + ")"
        values_sql = ", ".join([placeholders] * len(batch))
        sql = f"INSERT INTO `{table_name}` ({insert_columns}) VALUES {values_sql}"
        params: list[str] = []
        for row in batch:
            for csv_column, _ in column_map:
                params.append(str(row.get(csv_column, ""))[:2000])
        await dw_repository.execute_sql_with_params(sql, tuple(params))

    logger.info(
        f"样本表已建立: {table_name} rows={len(rows)} columns={len(db_columns)}"
    )
    return SampleTable(table_name=table_name, column_map=column_map, row_count=len(rows))


def format_table_infos(tables: list[TableInfo], columns: list[ColumnInfo]) -> str:
    """把数仓表/字段整理成 prompt 里的 YAML 结构。"""
    grouped: dict[str, list[ColumnInfo]] = {}
    for column in columns:
        grouped.setdefault(column.table_id, []).append(column)

    payload = []
    for table in tables:
        payload.append(
            {
                "name": table.name,
                "role": table.role,
                "description": table.description,
                "columns": [
                    {
                        "name": column.name,
                        "type": column.type,
                        "role": column.role,
                        "description": column.description,
                    }
                    for column in grouped.get(table.id, [])
                ],
            }
        )
    return yaml.dump(payload, allow_unicode=True, sort_keys=False)


_CLARIFY_RE = re.compile(r"CLARIFY\s*[:：]", re.IGNORECASE)

# 只有明确指向“我上传的那份样本”时才走样本提数；否则回退普通 Text2SQL。
_SAMPLE_KEYWORDS = ("样本", "上传", "附件", "csv", "CSV", "我给的", "我这份")


def _strip_table_mentions(text: str, tables: list[TableInfo]) -> str:
    """把数仓表名/表描述从需求里抹掉，避免“流水样本表”被误判成在说上传的样本。"""
    value = text or ""
    for table in tables:
        name = str(table.name or "")
        if name:
            value = value.replace(name, " ")
        description = str(table.description or "").strip()
        if description:
            value = value.replace(description, " ")
        head = name.split("_")[0] if "_" in name else ""
        if len(head) >= 3:
            value = re.sub(re.escape(head), " ", value, flags=re.IGNORECASE)
    return value


def requirement_needs_sample(
    requirement: str,
    sample_table: SampleTable,
    tables: list[TableInfo],
    has_hints: bool = False,
) -> bool:
    """判断当前需求是否真的要用上传的样本表。"""
    text = requirement or ""
    if has_hints:
        return True
    lowered = text.lower()
    for csv_column, db_column in sample_table.column_map:
        for token in (csv_column, db_column):
            token = str(token or "").strip()
            if token and token.lower() in lowered:
                return True
    stripped = _strip_table_mentions(text, tables)
    return any(keyword in stripped for keyword in _SAMPLE_KEYWORDS)


def extract_clarify(text: str) -> str:
    """从模型输出里取出反问内容（CLARIFY 协议）。"""
    value = (text or "").strip()
    match = _CLARIFY_RE.search(value)
    if not match:
        return ""
    return value[match.end() :].strip().strip("`").strip()


def _table_columns(table_id: str, columns: list[ColumnInfo]) -> list[ColumnInfo]:
    return [column for column in columns if column.table_id == table_id]


def _column_labels(column: ColumnInfo) -> list[str]:
    labels = [str(column.name or "")]
    labels.extend(str(alias).strip() for alias in (column.alias or []) if str(alias).strip())
    if column.description:
        labels.append(str(column.description).strip())
    return [label for label in labels if len(label) >= 2]


def _table_mentioned(table: TableInfo, text: str) -> bool:
    """判断需求里是否点名了这张表（全名 / 描述 / 名称前缀）。"""
    lowered = (text or "").lower()
    if not lowered:
        return False
    name = str(table.name or "")
    candidates = [name]
    if table.description:
        candidates.append(str(table.description))
    if "_" in name:
        candidates.append(name.split("_")[0])
    for token in candidates:
        token = token.strip().lower()
        if len(token) >= 3 and token in lowered:
            return True
    return False


def detect_join_gap(
    requirement: str,
    sample_table: SampleTable,
    tables: list[TableInfo],
    columns: list[ColumnInfo],
) -> str:
    """用户点名的字段若在目标表不存在，就不要让模型猜关联键，先反问。"""
    text = (requirement or "").strip()
    named_tables = [table for table in tables if _table_mentioned(table, text)]
    if len(named_tables) != 1:
        return ""
    target = named_tables[0]
    target_columns = _table_columns(target.id, columns)
    target_names = {column.name.lower() for column in target_columns}

    offender_label = ""
    offender_column: ColumnInfo | None = None
    for column in columns:
        if column.table_id == target.id or column.name.lower() in target_names:
            continue
        for label in _column_labels(column):
            if label in text:
                offender_label = label
                offender_column = column
                break
        if offender_column is not None:
            break
    sample_match = ""
    if offender_column is None:
        for csv_column, db_column in sample_table.column_map:
            if db_column.lower() in target_names:
                continue
            for label in (csv_column, db_column):
                if label and label in text:
                    offender_label = label
                    sample_match = db_column
                    break
            if sample_match:
                break
    if not offender_label:
        return ""

    field_names = "、".join(column.name for column in target_columns)
    lines = [
        f"{target.name} 没有「{offender_label}」对应的字段，不能按它直接关联。",
        f"{target.name} 现有字段：{field_names}。",
    ]
    options: list[str] = []
    if offender_column is not None:
        host = next(
            (table for table in tables if table.id == offender_column.table_id), None
        )
        if host is not None:
            host_names = {
                column.name.lower(): column.name
                for column in _table_columns(host.id, columns)
            }
            bridges = [
                column.name for column in target_columns if column.name.lower() in host_names
            ]
            if bridges:
                bridge = bridges[0]
                options.append(
                    f"先用样本的 {offender_column.name} 关联 {host.name}.{offender_column.name}，"
                    f"再用 {host.name}.{bridge} 关联 {target.name}.{bridge}"
                )
    if sample_match:
        options.append(f"直接用样本的 {sample_match} 关联 {target.name}.{sample_match}")
    sample_columns = [db_column for _, db_column in sample_table.column_map]
    for name in sample_columns:
        if name.lower() in target_names and name not in sample_match:
            options.append(f"用样本的 {name} 关联 {target.name}.{name}")
            break
    if options:
        lines.append("可选方案：")
        lines.extend(f"{index}) {option}；" for index, option in enumerate(options, 1))
        lines.append("请回复序号，或直接说明要用哪个字段关联。")
    else:
        lines.append("请说明要用哪个字段关联，我再重新提数。")
    return "\n".join(lines)


def zero_row_hint(
    requirement: str, tables: list[TableInfo], columns: list[ColumnInfo]
) -> str:
    """关联后 0 行时，提示关联键可能不对，并把目标表字段列给用户。"""
    text = (requirement or "").strip()
    named_tables = [table for table in tables if _table_mentioned(table, text)]
    field_text = ""
    if len(named_tables) == 1:
        target = named_tables[0]
        target_columns = _table_columns(target.id, columns)
        field_text = (
            f"{target.name} 现有字段："
            + "、".join(column.name for column in target_columns)
            + "。"
        )
    return (
        "SQL 已执行，但关联后没有匹配到任何数据，关联字段可能选错了。"
        f"{field_text}"
        "请告诉我应该用哪个字段关联（例如“样本的 cell 关联 a69 的 cell”），我再重新提数。"
    )


async def diagnose_zero_join(
    sample_table: SampleTable,
    sql: str,
    tables: list[TableInfo],
    columns: list[ColumnInfo],
    dw_repository: DWRepository,
) -> str:
    """0 行时判断到底是“字段选错”还是“样本值在目标表里不存在”。"""
    lowered = sql.lower()
    targets = [table for table in tables if table.name.lower() in lowered]
    if not targets:
        return ""
    sample_columns = [db_column for _, db_column in sample_table.column_map]
    for target in targets[:2]:
        target_columns = {
            column.name.lower(): column.name
            for column in _table_columns(target.id, columns)
        }
        for sample_column in sample_columns:
            if sample_column.lower() not in target_columns:
                continue
            overlap_rows_raw = await dw_repository.execute_sql(
                f"SELECT COUNT(*) AS overlap FROM `{sample_table.table_name}` s "
                f"JOIN `{target.name}` t ON s.`{sample_column}` = t.`{sample_column}`"
            )
            overlap_rows = int(overlap_rows_raw[0]["overlap"]) if overlap_rows_raw else 0
            if overlap_rows:
                continue
            sample_values = await dw_repository.execute_sql(
                f"SELECT `{sample_column}` AS v FROM `{sample_table.table_name}` LIMIT 3"
            )
            target_values = await dw_repository.execute_sql(
                f"SELECT `{sample_column}` AS v FROM `{target.name}` LIMIT 3"
            )
            sample_side = "、".join(str(row.get("v")) for row in sample_values) or "（空）"
            target_side = "、".join(str(row.get("v")) for row in target_values) or "（空）"
            return (
                f"SQL 已执行，但按「样本.{sample_column} = {target.name}.{sample_column}」"
                "关联得到 0 行。字段两边都存在，问题在数据：样本里没有任何值能在"
                f"{target.name} 里找到。\n"
                f"样本的 {sample_column} 示例：{sample_side}\n"
                f"{target.name}.{sample_column} 示例：{target_side}\n"
                "请确认样本是否取自这张表；如果取自别的表，请改用一个能对上的关联字段"
                "（例如样本的 cell 关联 a69 的 cell）。"
            )
    return ""


_SQL_FENCE_RE = re.compile(r"```(?:sql)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)


def _message_text(message: Any) -> str:
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in content
        )
    return str(content)


def clean_sql(text: str) -> str:
    value = (text or "").strip()
    fenced = _SQL_FENCE_RE.search(value)
    if fenced:
        value = fenced.group(1)
    value = value.strip().strip("`").strip()
    value = re.sub(r"^(sql|SQL)\s*[:：]\s*", "", value)
    return value.rstrip(";").strip()


async def generate_extract_sql(
    requirement: str,
    sample_table: SampleTable,
    table_infos_text: str,
    previous_sql: str = "",
    previous_error: str = "",
) -> str:
    prompt = PromptTemplate(
        template=load_prompt("sample_extract_sql"),
        input_variables=[
            "sample_table",
            "sample_row_count",
            "sample_columns",
            "table_infos",
            "requirement",
            "previous_sql",
            "previous_error",
        ],
    )
    value = prompt.invoke(
        {
            "sample_table": sample_table.table_name,
            "sample_row_count": sample_table.row_count,
            "sample_columns": sample_table.columns_text(),
            "table_infos": table_infos_text,
            "requirement": requirement,
            "previous_sql": previous_sql or "无",
            "previous_error": previous_error or "无",
        }
    )
    message = await llm.ainvoke(value)
    return clean_sql(_message_text(message))


async def build_and_run_extract(
    requirement: str,
    sample_table: SampleTable,
    tables: list[TableInfo],
    columns: list[ColumnInfo],
    dw_repository: DWRepository,
    retries: int = 1,
) -> tuple[str, list[dict[str, Any]], str]:
    """生成 SQL → EXPLAIN 校验 → 失败回喂错误重试 → 执行。

    返回 ``(sql, rows, clarify)``；``clarify`` 非空表示需要反问用户，
    此时不会执行 SQL（``rows`` 为空、``sql`` 可能为空）。
    """
    clarify = detect_join_gap(requirement, sample_table, tables, columns)
    if clarify:
        logger.info(f"样本提数需要先反问: {requirement}")
        return "", [], clarify

    table_infos_text = format_table_infos(tables, columns)
    sql = ""
    error = ""
    for _ in range(retries + 1):
        sql = await generate_extract_sql(
            requirement, sample_table, table_infos_text, sql, error
        )
        if not sql:
            error = "模型没有返回 SQL"
            continue
        clarify = extract_clarify(sql)
        if clarify:
            logger.info(f"模型要求澄清关联键: {clarify}")
            return "", [], clarify
        try:
            await dw_repository.validate_sql(sql)
            break
        except Exception as e:  # noqa: BLE001 - 错误信息要回喂给模型
            error = str(e)[:800]
            logger.warning(f"样本提数 SQL 校验失败，准备重试: {error}")
    else:
        raise AppException(
            500, "SAMPLE_EXTRACT_SQL_FAILED", f"生成 SQL 校验失败：{error}"
        )

    rows = await dw_repository.execute_sql(sql)
    logger.info(f"样本提数执行完成: {sample_table.table_name} rows={len(rows)}")
    clarify = ""
    if not rows and re.search(r"\bjoin\b", sql, re.IGNORECASE):
        clarify = await diagnose_zero_join(
            sample_table, sql, tables, columns, dw_repository
        )
        if not clarify:
            clarify = zero_row_hint(requirement, tables, columns)
    return sql, rows[:10000], clarify


async def build_extract_answer(
    requirement: str,
    sql: str,
    rows: list[dict[str, Any]],
    export_path: str | None,
) -> str:
    export_note = f"已自动写入：{export_path}" if export_path else "无"
    prompt = PromptTemplate(
        template=load_prompt("answer_sql_result"),
        input_variables=["query", "sql", "sql_result", "row_count", "export_note"],
    )
    value = prompt.invoke(
        {
            "query": requirement,
            "sql": sql,
            "sql_result": json.dumps(rows[:200], ensure_ascii=False, default=str),
            "row_count": len(rows),
            "export_note": export_note,
        }
    )
    message = await llm.ainvoke(value)
    return _message_text(message).strip()
