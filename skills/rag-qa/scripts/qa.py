"""
Wiki 问答引擎
检索相关 Wiki 页面 → 注入 LLM context → 生成答案
"""

import logging
from typing import Optional

from . import llm_backend
from .searcher import WikiSearcher

logger = logging.getLogger(__name__)


class WikiQA:
    """基于 Wiki 知识库的问答引擎"""

    def __init__(self, wiki_dir: str, index_path: str = None):
        self.searcher = WikiSearcher(wiki_dir=wiki_dir, index_path=index_path)

    def answer(self, question: str, top_k: int = 3, show_sources: bool = True) -> dict:
        """
        回答用户问题。

        流程：
        1. 检索相关 Wiki 页面
        2. 将页面内容注入 LLM context
        3. 生成答案

        Args:
            question: 用户问题
            top_k: 最多检索几个相关页面
            show_sources: 是否在回答中显示来源

        Returns:
            {
                "answer": str,
                "sources": [{"page_name", "entity_name", "relevance"}],
                "context_pages": int,
            }
        """
        # 1. 检索
        results = self.searcher.search(question, top_k=top_k)

        if not results:
            return {
                "answer": "抱歉，我在知识库中没有找到与您问题相关的信息。",
                "sources": [],
                "context_pages": 0,
            }

        # 2. 构建 context
        context_parts = []
        for r in results:
            content = self.searcher.get_page_content(r["page_name"])
            if content:
                context_parts.append(
                    f"=== {r['entity_name']} ({r['page_name']}) ===\n{content}"
                )

        context = "\n\n".join(context_parts)

        # 3. LLM 生成答案
        prompt = f"""请基于以下知识库内容回答用户的问题。

## 知识库内容
{context}

## 用户问题
{question}

## 回答要求
1. 只基于上述知识库内容回答，不要添加知识库中没有的信息
2. 如果知识库内容不足以回答问题，请明确说明
3. 引用具体数据和细节，让回答有说服力
4. 使用清晰的结构化格式回答"""

        system = (
            "你是一个知识库问答助手。严格基于提供的知识库内容回答问题，"
            "不编造信息。如果知识库中没有相关信息，请诚实说明。"
        )

        answer_text = llm_backend.chat_with_retry(prompt=prompt, system=system)

        # 4. 附加来源信息
        if show_sources:
            sources_text = "\n\n---\n📚 **来源**：" + "、".join(
                f"{r['entity_name']}" for r in results
            )
            answer_text += sources_text

        return {
            "answer": answer_text,
            "sources": [
                {
                    "page_name": r["page_name"],
                    "entity_name": r["entity_name"],
                    "relevance": r["relevance"],
                }
                for r in results
            ],
            "context_pages": len(results),
        }

    def chat(self, question: str) -> str:
        """简单接口：直接返回答案文本"""
        result = self.answer(question)
        return result["answer"]