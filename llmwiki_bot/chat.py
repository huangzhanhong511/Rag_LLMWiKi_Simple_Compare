"""
LLM Wiki 问答 (v3 - 多维索引匹配 + 完整页面)
基于预生成的 Wiki 页面 + 多维索引精确匹配 + GPT-5 生成回答
"""

import time
from llmwiki_bot.wiki_searcher import search, format_wiki_context
from shared.llm_client import chat_with_context_gpt5

SYSTEM_PROMPT = """你是一个原神游戏百科助手。请根据提供的 Wiki 页面内容准确回答用户的问题。
回答要求：
1. 严格基于 Wiki 页面内容回答，不要编造信息
2. 如果 Wiki 中没有相关信息，请如实说明
3. 回答简洁明了，使用中文
4. 如果问题涉及具体数值、技能描述或命座效果，请给出完整的细节"""


def ask(question: str, verbose: bool = False) -> dict:
    """
    LLM Wiki 问答：多维索引检索 + GPT-5 生成

    Returns:
        包含 answer, context, sources, time 的字典
    """
    start = time.time()

    # 1. 多维索引检索 Wiki 页面（返回完整页面）
    results = search(question, verbose=verbose)
    sources = list(dict.fromkeys(r["source"] for r in results))  # 去重保序

    if verbose:
        print(f"\n📖 检索到 {len(results)} 个 Wiki 页面，来源: {sources}")
        for r in results:
            layer = r.get("match_layer", "unknown")
            print(f"  - {r['source']} (分数: {r['score']:.1f}, 匹配层: {layer})")

    if not results:
        elapsed = time.time() - start
        return {
            "answer": "抱歉，Wiki 中没有找到与您问题相关的信息。",
            "context": "",
            "sources": [],
            "time": elapsed,
        }

    # 2. 构建上下文（完整 Wiki 页面）
    context = format_wiki_context(results)

    # 3. 生成回答 (GPT-5)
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
    print("📖 原神 LLM Wiki 问答机器人 (v3)")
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

        print("🔍 检索 Wiki...")
        result = ask(question, verbose=True)

        print(f"\n💬 回答 ({result['time']:.1f}s):")
        print("-" * 40)
        print(result["answer"])
        print("-" * 40)
        print()


if __name__ == "__main__":
    interactive()