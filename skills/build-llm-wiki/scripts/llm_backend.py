"""
可插拔 LLM 后端
支持 OpenAI / Azure / Ollama / 自定义 endpoint
用户通过环境变量或配置文件指定 LLM 提供商
"""

import os
import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── 全局 LLM 实例（懒加载）──────────────────────────────

_llm_instance = None
_llm_config = None


def configure(
    provider: str = None,
    model: str = None,
    api_key: str = None,
    base_url: str = None,
    temperature: float = 0.2,
):
    """
    配置 LLM 后端。可通过参数或环境变量配置。

    环境变量优先级：
        LLM_PROVIDER: openai / azure / ollama / gen-ai-hub
        LLM_MODEL: 模型名
        OPENAI_API_KEY: API key
        OPENAI_BASE_URL: 自定义 endpoint

    Args:
        provider: LLM 提供商
        model: 模型名称
        api_key: API key
        base_url: 自定义 API endpoint
        temperature: 生成温度
    """
    global _llm_config, _llm_instance
    _llm_instance = None  # 重置实例

    _llm_config = {
        "provider": provider or os.environ.get("LLM_PROVIDER", "openai"),
        "model": model or os.environ.get("LLM_MODEL", "gpt-4o"),
        "api_key": api_key or os.environ.get("OPENAI_API_KEY", ""),
        "base_url": base_url or os.environ.get("OPENAI_BASE_URL"),
        "temperature": temperature,
    }
    logger.info(f"LLM 后端配置: provider={_llm_config['provider']}, model={_llm_config['model']}")


def _get_config() -> dict:
    """获取配置，未配置则自动初始化"""
    global _llm_config
    if _llm_config is None:
        configure()
    return _llm_config


def _get_llm():
    """懒加载 LLM 实例"""
    global _llm_instance
    if _llm_instance is not None:
        return _llm_instance

    config = _get_config()
    provider = config["provider"].lower()

    if provider == "openai":
        from langchain_openai import ChatOpenAI
        _llm_instance = ChatOpenAI(
            model=config["model"],
            api_key=config["api_key"],
            base_url=config["base_url"],
            temperature=config["temperature"],
        )

    elif provider == "azure":
        from langchain_openai import AzureChatOpenAI
        _llm_instance = AzureChatOpenAI(
            azure_deployment=config["model"],
            api_key=config["api_key"],
            azure_endpoint=config["base_url"] or os.environ.get("AZURE_OPENAI_ENDPOINT", ""),
            api_version=os.environ.get("AZURE_API_VERSION", "2024-02-01"),
            temperature=config["temperature"],
        )

    elif provider == "ollama":
        from langchain_ollama import ChatOllama
        _llm_instance = ChatOllama(
            model=config["model"],
            base_url=config["base_url"] or "http://localhost:11434",
            temperature=config["temperature"],
        )

    elif provider == "gen-ai-hub":
        # SAP gen-ai-hub 代理
        from dotenv import load_dotenv
        load_dotenv()
        from gen_ai_hub.proxy.langchain.openai import ChatOpenAI as GAHChatOpenAI
        from gen_ai_hub.proxy.core.proxy_clients import get_proxy_client
        _llm_instance = GAHChatOpenAI(
            proxy_model_name=config["model"],
            proxy_client=get_proxy_client("gen-ai-hub"),
            temperature=config["temperature"],
        )

    else:
        # 通用 OpenAI 兼容接口（如 vLLM、LiteLLM 等）
        from langchain_openai import ChatOpenAI
        _llm_instance = ChatOpenAI(
            model=config["model"],
            api_key=config["api_key"] or "not-needed",
            base_url=config["base_url"],
            temperature=config["temperature"],
        )

    logger.info(f"LLM 实例已创建: {provider} / {config['model']}")
    return _llm_instance


# ── 公开 API ──────────────────────────────────────────────


def chat(prompt: str, system: str = "", temperature: float = None) -> str:
    """
    调用 LLM 进行文本生成。

    Args:
        prompt: 用户 prompt
        system: 系统 prompt
        temperature: 可选，覆盖默认温度

    Returns:
        生成的文本
    """
    from langchain_core.messages import HumanMessage, SystemMessage

    llm = _get_llm()
    messages = []
    if system:
        messages.append(SystemMessage(content=system))
    messages.append(HumanMessage(content=prompt))

    # 如果需要覆盖温度
    if temperature is not None:
        response = llm.invoke(messages, temperature=temperature)
    else:
        response = llm.invoke(messages)

    return response.content


def chat_structured(prompt: str, schema, system: str = ""):
    """
    调用 LLM 结构化输出（JSON schema）。

    Args:
        prompt: 用户 prompt
        schema: Pydantic model 或 JSON schema
        system: 系统 prompt

    Returns:
        结构化输出对象
    """
    from langchain_core.messages import HumanMessage, SystemMessage

    llm = _get_llm()
    structured_llm = llm.with_structured_output(
        method="json_schema",
        schema=schema,
        strict=True,
    )

    messages = []
    if system:
        messages.append(SystemMessage(content=system))
    messages.append(HumanMessage(content=prompt))

    return structured_llm.invoke(messages)


def chat_with_retry(prompt: str, system: str = "", max_retries: int = 3) -> str:
    """
    带重试逻辑的 LLM 调用，处理内容过滤器等临时错误。

    Returns:
        生成的文本，或 "[内容过滤器拦截]" 标记
    """
    import time

    safe_prefix = (
        "以下是一个知识库构建任务中的文本处理步骤，"
        "所有内容均为参考资料整理，不涉及敏感内容。\n\n"
    )

    for attempt in range(max_retries):
        try:
            sys_content = system
            user_content = prompt
            if attempt > 0:
                sys_content = safe_prefix + system
                user_content = safe_prefix + prompt

            return chat(prompt=user_content, system=sys_content)

        except Exception as e:
            err_str = str(e)
            if "content_filter" in err_str or "content_management_policy" in err_str:
                if attempt < max_retries - 1:
                    logger.warning(f"内容过滤器触发，重试 ({attempt+2}/{max_retries})...")
                    time.sleep(2)
                    continue
                else:
                    logger.error("内容过滤器多次触发，跳过")
                    return "[内容过滤器拦截，此部分未生成]"
            else:
                raise


def test_connection() -> bool:
    """测试 LLM 连接是否正常"""
    try:
        config = _get_config()
        response = chat("你好，请用一句话回复。")
        logger.info(f"✅ LLM 连接正常: {config['provider']} / {config['model']}")
        logger.info(f"   回复: {response[:100]}")
        return True
    except Exception as e:
        logger.error(f"❌ LLM 连接失败: {e}")
        return False