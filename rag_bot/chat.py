"""
RAG 问答模块
支持两种模式：
  1. 基础版：小 chunk 检索 → 直接用 chunk 做上下文
  2. Small-to-Big：小 chunk 检索 → 回溯完整父文档做上下文
"""

import time
from rag_bot.retriever import (
    retrieve, format_context,
    retrieve_small_to_big, format_context_s2b,
)
from shared.llm_client import chat_with_context_gpt5

SYSTEM_PROMPT = """你是一个原神游戏百科助手。请根据提供的参考资料准确回答用户的问题。
回答要求：
1. 基于参考资料内容回答，不要编造信息
2. 如果参考资料中没有相关信息，请如实说明
3. 回答简洁明了，使用中文"""


def ask(question: str, top_k: int = 5, verbose: bool = False) -> dict:
    """
    RAG 基础版问答：小 chunk 检索 → chunk 上下文 → GPT-5 生成

    Returns:
        包含 answer, context, sources, time 的字典
    """
    start = time.time()

    # 1. 检索 chunks
    results = retrieve(question, top_k=top_k)
    context = format_context(results)
    sources = list(set(r["source"] for r in results))

    if verbose:
        print(f"\n📚 检索到 {len(results)} 个相关片段，来源: {sources}")
        for i, r in enumerate(results, 1):
            print(f"  [{i}] {r['source']}/{r['section']} (距离: {r['distance']:.4f})")

    # 2. 生成回答 (GPT-5)
    answer = chat_with_context_gpt5(
        question=question,
        context=context,
        system=SYSTEM_PROMPT,
    )

    elapsed = time.time() - start

    return {
        "answer": answer,
        "context": context,
        "sources": sources,
        "time": elapsed,
    }


def ask_s2b(question: str, top_k: int = 5, verbose: bool = False) -> dict:
    """
    RAG Small-to-Big 问答：
      小 chunk 检索（精准匹配）→ 回溯完整父文档（上下文完整）→ GPT-5 生成

    Returns:
        包含 answer, context, sources, time 的字典
    """
    start = time.time()

    # 1. Small-to-Big 检索：chunk 检索 → 父文档回溯
    results = retrieve_small_to_big(question, top_k=top_k)
    context = format_context_s2b(results)
    sources = [r["source"] for r in results]

    if verbose:
        print(f"\n📖 Small-to-Big: 检索到 {len(results)} 个父文档，来源: {sources}")
        for i, r in enumerate(results, 1):
            chunks = r.get("match_chunks", 0)
            dist = r.get("min_distance", 0)
            print(f"  [{i}] {r['source']} (命中 {chunks} chunks, 最近距离: {dist:.4f})")

    if not results:
        elapsed = time.time() - start
        return {
            "answer": "抱歉，没有找到与您问题相关的信息。",
            "context": "",
            "sources": [],
            "time": elapsed,
        }

    # 2. 生成回答 (GPT-5)
    answer = chat_with_context_gpt5(
        question=question,
        context=context,
        system=SYSTEM_PROMPT,
    )

    elapsed = time.time() - start

    return {
        "answer": answer,
        "context": context,
        "sources": sources,
        "time": elapsed,
    }


def interactive():
    """交互式问答循环"""
    print("=" * 50)
    print("🤖 原神 RAG 问答机器人")
    print("=" * 50)
    print("输入问题开始对话，输入 'quit' 退出\n")

    while True:
        try:
            question = input("❓ 你的问题: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n👋 再见！")
            break

        if not question:
            continue
        if question.lower() in ("quit", "exit", "q"):
            print("👋 再见！")
            break

        print("🔍 检索中...")
        result = ask(question, verbose=True)

        print(f"\n💬 回答 ({result['time']:.1f}s):")
        print("-" * 40)
        print(result["answer"])
        print("-" * 40)
        print()


if __name__ == "__main__":
    interactive()