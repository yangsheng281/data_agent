import sys

from langchain.chat_models import init_chat_model

from app.agent.mock_llm import MockChatModel
from app.conf.app_config import app_config

# 未配置网关时给一个语法合法但不可达的占位地址，避免构造期抛错
_PLACEHOLDER_BASE_URL = "http://127.0.0.1:9/v1"

if app_config.llm.provider == "mock":
    # 沙箱没有公网出口、内网模型网关又未进白名单时，用离线兜底模型跑通链路
    print("[llm] LLM_PROVIDER=mock：使用离线兜底模型（不会发起任何外部网络请求）",
          file=sys.stderr)
    llm = MockChatModel()
else:
    if not app_config.llm.base_url:
        # 大模型网关不是平台中间件，缺配置时只告警不阻断启动：
        # 服务仍可提供健康检查/元数据等接口，具体调用会失败并暴露原因。
        print("[llm] 大模型地址未配置（LLM_BASE_URL 为空），大模型调用将不可用", file=sys.stderr)

    extra = {}
    if not app_config.llm.enable_thinking:
        # 阿里云 MAAS 的 deepseek 默认长思考：一次调用 40-70s，链路 8+ 次串行
        # 必然超过 60/180s 超时。关闭思考后同样请求约 1s 返回。
        extra["extra_body"] = {"enable_thinking": False}

    llm = init_chat_model(
        model=app_config.llm.model_name,
        model_provider="openai",
        # 内网网关未提供 key 时用占位串，避免 langchain 构造期抛错（真实调用会 401）。
        api_key=app_config.llm.api_key or "not-needed",
        base_url=app_config.llm.base_url or _PLACEHOLDER_BASE_URL,
        temperature=0,
        **extra,
    )
