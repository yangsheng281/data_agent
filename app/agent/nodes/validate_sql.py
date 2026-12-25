import re

from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState
from app.core.log import logger


async def validate_sql(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "验证SQL", "status": "running"})

    dw_repository = runtime.context["dw_repository"]

    sql = state["sql"]

    # “列出所有表”这类问题模型常生成 SHOW TABLES：它既不在校验白名单里，也会
    # 把当前库里的全部物理表暴露出去（绕过权限过滤）。这里按已过滤的表信息
    # 改写成只看得到授权表的 SELECT，保证结果集与权限一致。
    if re.match(r"(?i)^\s*show\s+(full\s+)?tables\b", sql or ""):
        table_names = [info["name"] for info in (state.get("table_infos") or [])]
        if table_names:
            safe = [name.replace("'", "''") for name in table_names]
            rewritten = " UNION ALL ".join(f"SELECT '{name}' AS `表名`" for name in safe)
            writer({"type": "progress", "step": "验证SQL", "status": "success"})
            logger.info(f"SHOW TABLES 改写为权限内表清单: {rewritten}")
            return {"sql": rewritten, "error": None}

    try:
        await dw_repository.validate_sql(sql)
        writer({"type": "progress", "step": "验证SQL", "status": "success"})
        logger.info(f"SQL验证成功: {sql}")
        return {"error": None}
    except Exception as e:
        writer({"type": "progress", "step": "验证SQL", "status": "error"})
        logger.error(f"SQL验证失败: {sql}")
        return {"error": str(e)}
