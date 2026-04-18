"""
Wiki 检索器
基于倒排索引的精确检索 + LLM 意图理解
"""

import os
import json
import logging
from pathlib import Path
from typing import Optional

from . import llm_backend

logger = logging.getLogger(__name__)


class WikiSearcher:
    """Wiki 知识库检索器"""

    def __init__(self, wiki_dir: str, index_path: str = None):
        """
        Args:
            wiki_dir: Wiki 页面目录
            index_path: 索引文件路径（默认 wiki_dir/wiki_index.json）
        """
        self.wiki_dir = wiki_dir
        self.index_path = index_path or os.path.join(wiki_dir, "wiki_index.json")

        if not os.path.exists(self.index_path):
            raise FileNotFoundError(f"索引文件不存在: {self.index_path}")

        with open(self.index_path, "r", encoding="utf-8") as f:
            self.index = json.load(f)

        self.pages = self.index.get("pages", {})
        self.inverted = self.index.get("inverted", {})
        logger.info(
            f"Wiki 检索器初始化: {len(self.pages)} 页面, "
            f"{len(self.inverted)} 索引条目"
        )

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        """
        检索 Wiki 页面。

        流程：
        1. 精确匹配：query 或其子串是否命中倒排索引
        2. 模糊匹配：倒排索引 key 中包含 query 的
        3. LLM 意图理解（如果以上均无结果）

        Args:
            query: 用户查询
            top_k: 返回最多几个页面

        Returns:
            [{page_name, entity_name, relevance, wiki_path, content_preview}]
        """
        results = []

        # 1. 精确匹配
        exact_pages = self._exact_match(query)
        for pname in exact_pages:
            results.append(self._build_result(pname, relevance="exact"))

        # 2. 模糊匹配（如果精确匹配不够）
        if len(results) < top_k:
            fuzzy_pages = self._fuzzy_match(query, exclude=set(r["page_name"] for r in results))
            for pname in fuzzy_pages:
                results.append(self._build_result(pname, relevance="fuzzy"))
                if len(results) >= top_k:
                    break

        # 3. LLM 意图理解（最后的兜底）
        if not results:
            llm_pages = self._llm_intent_match(query)
            for pname in llm_pages:
                results.append(self._build_result(pname, relevance="llm_intent"))
                if len(results) >= top_k:
                    break

        return results[:top_k]

    def get_page_content(self, page_name: str) -> Optional[str]:
        """获取 Wiki 页面完整内容"""
        wiki_path = os.path.join(self.wiki_dir, f"{page_name}.md")
        if os.path.exists(wiki_path):
            return Path(wiki_path).read_text(encoding="utf-8")
        return None

    def get_page_section(self, page_name: str, section_name: str) -> Optional[str]:
        """获取 Wiki 页面的特定章节"""
        content = self.get_page_content(page_name)
        if not content:
            return None

        # 解析 Markdown 章节
        lines = content.split("\n")
        section_lines = []
        in_section = False
        section_level = 0

        for line in lines:
            if line.startswith("#"):
                level = len(line) - len(line.lstrip("#"))
                heading = line.lstrip("#").strip()
                if section_name.lower() in heading.lower():
                    in_section = True
                    section_level = level
                    section_lines.append(line)
                    continue
                elif in_section and level <= section_level:
                    break

            if in_section:
                section_lines.append(line)

        return "\n".join(section_lines) if section_lines else None

    def list_pages(self) -> list[str]:
        """列出所有 Wiki 页面"""
        return sorted(self.pages.keys())

    # ── 内部匹配方法 ──────────────────────────────────

    def _exact_match(self, query: str) -> list[str]:
        """精确匹配：query 在倒排索引中"""
        key = query.strip().lower()
        pages = set()

        # 完全匹配
        if key in self.inverted:
            pages.update(self.inverted[key])

        # 分词匹配（简单按空格分割）
        for token in key.split():
            if token in self.inverted:
                pages.update(self.inverted[token])

        return list(pages)

    def _fuzzy_match(self, query: str, exclude: set = None) -> list[str]:
        """模糊匹配：倒排索引 key 包含 query"""
        if exclude is None:
            exclude = set()

        key = query.strip().lower()
        scores = {}  # page_name -> match_count

        for idx_key, page_names in self.inverted.items():
            if key in idx_key or idx_key in key:
                for pname in page_names:
                    if pname not in exclude:
                        scores[pname] = scores.get(pname, 0) + 1

        # 按匹配次数排序
        sorted_pages = sorted(scores.keys(), key=lambda p: scores[p], reverse=True)
        return sorted_pages

    def _llm_intent_match(self, query: str) -> list[str]:
        """LLM 意图理解：让 LLM 判断 query 最可能对应哪些页面"""
        page_list = "\n".join(
            f"- {pname}: {self.pages[pname].get('entity_name', pname)}"
            for pname in sorted(self.pages.keys())
        )

        prompt = f"""用户问了一个问题："{query}"

以下是知识库中所有页面的列表：
{page_list}

请判断用户的问题最可能和哪些页面相关？返回最相关的页面名称（page_name），每行一个。
如果没有相关页面，返回"无"。
只输出页面名，不要其他文字。"""

        response = llm_backend.chat(prompt=prompt, system="你是一个检索意图分析专家。")

        pages = []
        for line in response.strip().split("\n"):
            line = line.strip().lstrip("- ").strip()
            if line and line != "无" and line in self.pages:
                pages.append(line)

        return pages

    def _build_result(self, page_name: str, relevance: str) -> dict:
        """构建检索结果"""
        page_info = self.pages.get(page_name, {})
        content = self.get_page_content(page_name)
        preview = content[:300] + "..." if content and len(content) > 300 else (content or "")

        return {
            "page_name": page_name,
            "entity_name": page_info.get("entity_name", page_name),
            "relevance": relevance,
            "wiki_path": os.path.join(self.wiki_dir, f"{page_name}.md"),
            "content_preview": preview,
        }