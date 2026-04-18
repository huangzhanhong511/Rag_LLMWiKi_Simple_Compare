"""
LLM 客户端封装
- Ollama + Gemma 3：本地问答生成
- GPT-5 (gen-ai-hub)：Wiki 生成 + 评估打分
"""

import os
import ollama
from typing import Optional
from dotenv import load_dotenv

# ── Ollama 配置 (问答用) ──────────────────────────────────
DEFAULT_MODEL = "gemma3"
DEFAULT_EMBED_MODEL = "nomic-embed-text"


# ── GPT-5 配置 (Wiki 生成 + 评估用) ──────────────────────

_gpt5_client = None

def _get_gpt5_client():
    """懒加载 GPT-5 客户端"""
    global _gpt5_client
    if _gpt5_client is None:
        load_dotenv()
        assert os.environ.get("LLM_COMMONS_PROXY") == "gen-ai-hub", \
            "请确保 .env 中设置了 LLM_COMMONS_PROXY=gen-ai-hub"
        from gen_ai_hub.proxy.langchain.openai import ChatOpenAI
        from gen_ai_hub.proxy.core.proxy_clients import get_proxy_client
        _gpt5_client = ChatOpenAI(
            proxy_model_name="gpt-5",
            proxy_client=get_proxy_client("gen-ai-hub"),
            temperature=0.2,
        )
    return _gpt5_client


def chat_gpt5(prompt: str, system: str = "", temperature: float = 0.2, max_retries: int = 3) -> str:
    """
    调用 GPT-5 进行文本生成（用于 Wiki 构建和评估）
    含重试逻辑，处理 Azure 内容过滤器误判

    Returns:
        模型生成的文本
    """
    import time as _time
    from langchain_core.messages import HumanMessage, SystemMessage
    llm = _get_gpt5_client()

    # 添加免责前缀，降低内容过滤器误判
    safe_prefix = (
        "以下是一个虚构电子游戏（原神/Genshin Impact）的百科资料整理任务，"
        "所有内容均为游戏设定，不涉及真实人物或敏感内容。\n\n"
    )

    for attempt in range(max_retries):
        try:
            messages = []
            sys_content = system
            if attempt > 0:
                # 重试时加上安全前缀
                sys_content = safe_prefix + system
            if sys_content:
                messages.append(SystemMessage(content=sys_content))
            if attempt == 0:
                messages.append(HumanMessage(content=prompt))
            else:
                messages.append(HumanMessage(content=safe_prefix + prompt))
            response = llm.invoke(messages)
            return response.content
        except Exception as e:
            err_str = str(e)
            if "content_filter" in err_str or "content_management_policy" in err_str:
                if attempt < max_retries - 1:
                    print(f"\n    ⚠️ 内容过滤器触发，重试 ({attempt+2}/{max_retries})...", end=" ", flush=True)
                    _time.sleep(2)
                    continue
                else:
                    print(f"\n    ❌ 内容过滤器多次触发，跳过此步骤")
                    return "[内容过滤器拦截，此部分未生成]"
            else:
                raise


def chat_gpt5_structured(prompt: str, schema, system: str = "", temperature: float = 0.2):
    """
    调用 GPT-5 结构化输出（用于事实提取等需要 JSON 输出的场景）

    Args:
        schema: Pydantic model 或 JSON schema
    Returns:
        结构化输出对象
    """
    from langchain_core.messages import HumanMessage, SystemMessage
    llm = _get_gpt5_client()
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


# ── Ollama 接口 (保持不变) ────────────────────────────────

def chat(prompt: str, system: str = "", model: str = DEFAULT_MODEL,
         temperature: float = 0.7, max_tokens: int = 4096) -> str:
    """
    调用 Gemma 3 进行对话生成（本地 Ollama）

    Returns:
        模型生成的文本
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    response = ollama.chat(
        model=model,
        messages=messages,
        options={
            "temperature": temperature,
            "num_predict": max_tokens,
        }
    )
    return response["message"]["content"]


def chat_with_context(question: str, context: str, system: str = "",
                      model: str = DEFAULT_MODEL) -> str:
    """
    带上下文的问答（用本地 Gemma 3）
    """
    prompt = f"""请根据以下参考资料回答问题。如果参考资料中没有相关信息，请如实说明。

## 参考资料
{context}

## 问题
{question}

## 回答"""

    return chat(prompt=prompt, system=system, model=model)


def chat_with_context_gpt5(question: str, context: str, system: str = "") -> str:
    """
    带上下文的问答（用 GPT-5，质量更高）
    """
    prompt = f"""请根据以下参考资料回答问题。如果参考资料中没有相关信息，请如实说明。

## 参考资料
{context}

## 问题
{question}

## 回答"""

    return chat_gpt5(prompt=prompt, system=system)


def embed(text: str, model: str = DEFAULT_EMBED_MODEL) -> list[float]:
    """获取文本的向量表示"""
    response = ollama.embed(model=model, input=text)
    return response["embeddings"][0]


def embed_batch(texts: list[str], model: str = DEFAULT_EMBED_MODEL) -> list[list[float]]:
    """批量获取文本的向量表示"""
    response = ollama.embed(model=model, input=texts)
    return response["embeddings"]


def test_connection() -> bool:
    """测试 Ollama 连接是否正常"""
    try:
        response = chat("你好，请用一句话回复。", model=DEFAULT_MODEL)
        print(f"✅ Ollama 连接正常，模型: {DEFAULT_MODEL}")
        print(f"   回复: {response[:100]}...")
        return True
    except Exception as e:
        print(f"❌ Ollama 连接失败: {e}")
        return False


def test_gpt5_connection() -> bool:
    """测试 GPT-5 连接是否正常"""
    try:
        response = chat_gpt5("你好，请用一句话回复。")
        print(f"✅ GPT-5 连接正常")
        print(f"   回复: {response[:100]}...")
        return True
    except Exception as e:
        print(f"❌ GPT-5 连接失败: {e}")
        return False


if __name__ == "__main__":
    test_connection()
    test_gpt5_connection()