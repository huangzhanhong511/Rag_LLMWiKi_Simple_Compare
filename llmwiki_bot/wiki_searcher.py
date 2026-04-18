"""
LLM Wiki 检索模块 (v3 - 多维索引匹配)

核心思路：通过多维索引精确定位 Wiki 页面，返回完整页面内容。
与 RAG 的本质区别：不切 chunk，不做向量搜索，而是索引匹配→整页返回。

匹配策略（4 层，逐层降级）：
  Layer 1: 实体名精确匹配（最快最可靠）
  Layer 2: 倒排索引匹配（技能名、术语、命座名 → 页面）
  Layer 3: 属性结构化查询（元素=X, 武器=Y）
  Layer 4: 页面级语义匹配（摘要 embedding 兜底）
"""

import os
import re
from llmwiki_bot.wiki_indexer import load_index, build_all_indexes, WIKI_DIR, INDEX_PATH


# ─── 额外的中文别名映射（补充索引中没有的常见说法）────
ALIAS_MAP = {
    "胡桃": "Hu_Tao",
    "雷电将军": "Raiden_Shogun",
    "雷电": "Raiden_Shogun",
    "将军": "Raiden_Shogun",
    "雷神": "Raiden_Shogun",
    "钟离": "Zhongli",
    "岩王爷": "Zhongli",
    "甘雨": "Ganyu",
    "纳西妲": "Nahida",
    "草神": "Nahida",
    "小吉祥草王": "Nahida",
    "芙宁娜": "Furina",
    "水神": "Furina",
}


def _load_page_content(page_name: str, wiki_dir: str = WIKI_DIR) -> str:
    """加载 Wiki 页面的完整内容"""
    path = os.path.join(wiki_dir, f"{page_name}.md")
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _load_all_pages(wiki_dir: str = WIKI_DIR) -> dict[str, str]:
    """加载所有 Wiki 页面"""
    import glob
    pages = {}
    for filepath in sorted(glob.glob(os.path.join(wiki_dir, "*.md"))):
        name = os.path.basename(filepath).replace(".md", "")
        if name == "manifest":
            continue
        with open(filepath, "r", encoding="utf-8") as f:
            pages[name] = f.read()
    return pages


# ═══════════════════════════════════════════════════
# Layer 1: 实体名精确匹配
# ═══════════════════════════════════════════════════

def _layer1_entity_match(query: str, index_data: dict) -> list[str]:
    """
    Layer 1: 从查询中识别角色名，精确匹配到页面。
    最快最可靠的匹配方式。
    """
    matched = set()
    query_lower = query.lower()

    # 1a. 先查别名映射（常见中文名）
    for alias, page_name in ALIAS_MAP.items():
        if alias in query:
            matched.add(page_name)

    # 1b. 再查索引中的 names
    pages = index_data.get("pages", {})
    for page_name, idx in pages.items():
        for name in idx.get("names", []):
            if name.lower() in query_lower or name in query:
                matched.add(page_name)

    return list(matched)


# ═══════════════════════════════════════════════════
# Layer 2: 倒排索引匹配
# ═══════════════════════════════════════════════════

def _layer2_inverted_match(query: str, index_data: dict) -> list[tuple[str, float]]:
    """
    Layer 2: 通过倒排索引匹配技能名、术语、命座名、称号。
    返回 [(page_name, score), ...] 按匹配分排序。
    """
    inverted = index_data.get("inverted", {})
    query_lower = query.lower()

    page_scores: dict[str, float] = {}

    for term, pages in inverted.items():
        # 检查查询中是否包含该索引词
        if term in query_lower or term in query:
            for page_name in pages:
                page_scores[page_name] = page_scores.get(page_name, 0) + 1.0

    # 按分数排序
    ranked = sorted(page_scores.items(), key=lambda x: x[1], reverse=True)
    return ranked


# ═══════════════════════════════════════════════════
# Layer 3: 属性结构化查询
# ═══════════════════════════════════════════════════

# 属性关键词映射
ELEMENT_KEYWORDS = {
    "火元素": "火", "火": "火",
    "水元素": "水", "水": "水",
    "冰元素": "冰", "冰": "冰",
    "雷元素": "雷", "雷": "雷",
    "草元素": "草", "草": "草",
    "岩元素": "岩", "岩": "岩",
    "风元素": "风", "风": "风",
}

WEAPON_KEYWORDS = {
    "长柄武器": "长柄武器", "长枪": "长柄武器", "枪": "长柄武器",
    "单手剑": "单手剑", "剑": "单手剑",
    "弓": "弓", "弓箭": "弓",
    "法器": "法器", "催化": "法器",
    "双手剑": "双手剑", "大剑": "双手剑",
}

REGION_KEYWORDS = {
    "璃月": "璃月",
    "稻妻": "稻妻",
    "枫丹": "枫丹",
    "须弥": "须弥",
    "蒙德": "蒙德",
}


def _layer3_attribute_match(query: str, index_data: dict) -> list[str]:
    """
    Layer 3: 属性结构化查询。
    识别查询中的元素/武器/地区属性词，匹配对应角色。
    """
    pages = index_data.get("pages", {})
    matched = set()

    # 检测查询中的属性词
    target_element = None
    target_weapon = None
    target_region = None

    for kw, val in ELEMENT_KEYWORDS.items():
        if kw in query:
            target_element = val
            break

    for kw, val in WEAPON_KEYWORDS.items():
        if kw in query:
            target_weapon = val
            break

    for kw, val in REGION_KEYWORDS.items():
        if kw in query:
            target_region = val
            break

    if not (target_element or target_weapon or target_region):
        return []

    for page_name, idx in pages.items():
        attrs = idx.get("attributes", {})
        match = True
        if target_element and attrs.get("element") != target_element:
            match = False
        if target_weapon and attrs.get("weapon") != target_weapon:
            match = False
        if target_region and target_region not in attrs.get("region", ""):
            match = False
        if match:
            matched.add(page_name)

    return list(matched)


# ═══════════════════════════════════════════════════
# Layer 4: 页面级语义匹配（轻量兜底）
# ═══════════════════════════════════════════════════

def _layer4_content_match(query: str, wiki_dir: str = WIKI_DIR) -> list[tuple[str, float]]:
    """
    Layer 4: 基于页面内容的关键词统计匹配（兜底）。
    不使用向量搜索，而是简单的词频匹配。
    """
    pages = _load_all_pages(wiki_dir)
    query_words = set(re.findall(r'[\u4e00-\u9fff]{2,}|\w{2,}', query.lower()))

    if not query_words:
        return []

    scores = []
    for name, content in pages.items():
        content_lower = content.lower()
        score = 0.0
        for word in query_words:
            count = content_lower.count(word)
            if count > 0:
                score += count * 0.1
        if score > 0:
            scores.append((name, score))

    scores.sort(key=lambda x: x[1], reverse=True)
    return scores


# ═══════════════════════════════════════════════════
# 统一检索接口
# ═══════════════════════════════════════════════════

def search(query: str, wiki_dir: str = WIKI_DIR, verbose: bool = False) -> list[dict]:
    """
    多维索引检索：通过 4 层匹配定位 Wiki 页面，返回完整页面内容。

    Returns:
        list[dict]: 每个 dict 包含:
            - source: 页面名
            - content: 完整 Wiki 页面内容
            - score: 匹配分数
            - match_layer: 匹配层级
    """
    index_data = load_index()

    results = []
    matched_pages = set()

    # Layer 1: 实体名精确匹配
    l1_pages = _layer1_entity_match(query, index_data)
    if l1_pages:
        if verbose:
            print(f"  [Layer 1 实体名] 命中: {l1_pages}")
        for page_name in l1_pages:
            if page_name not in matched_pages:
                content = _load_page_content(page_name, wiki_dir)
                if content:
                    results.append({
                        "source": page_name,
                        "content": content,
                        "score": 10.0,
                        "match_layer": "L1_entity",
                    })
                    matched_pages.add(page_name)

    # Layer 2: 倒排索引匹配
    l2_ranked = _layer2_inverted_match(query, index_data)
    if l2_ranked:
        if verbose:
            print(f"  [Layer 2 倒排索引] 命中: {l2_ranked[:5]}")
        for page_name, score in l2_ranked:
            if page_name not in matched_pages:
                content = _load_page_content(page_name, wiki_dir)
                if content:
                    results.append({
                        "source": page_name,
                        "content": content,
                        "score": 5.0 + score,
                        "match_layer": "L2_inverted",
                    })
                    matched_pages.add(page_name)

    # Layer 3: 属性结构化查询
    l3_pages = _layer3_attribute_match(query, index_data)
    if l3_pages:
        if verbose:
            print(f"  [Layer 3 属性查询] 命中: {l3_pages}")
        for page_name in l3_pages:
            if page_name not in matched_pages:
                content = _load_page_content(page_name, wiki_dir)
                if content:
                    results.append({
                        "source": page_name,
                        "content": content,
                        "score": 3.0,
                        "match_layer": "L3_attribute",
                    })
                    matched_pages.add(page_name)

    # Layer 4: 兜底内容匹配（只在前面都没命中时触发）
    if not results:
        l4_ranked = _layer4_content_match(query, wiki_dir)
        if l4_ranked:
            if verbose:
                print(f"  [Layer 4 内容兜底] 命中: {l4_ranked[:3]}")
            # 只取最相关的 1-2 个
            for page_name, score in l4_ranked[:2]:
                content = _load_page_content(page_name, wiki_dir)
                if content:
                    results.append({
                        "source": page_name,
                        "content": content,
                        "score": score,
                        "match_layer": "L4_content",
                    })

    # 按分数排序
    results.sort(key=lambda x: x["score"], reverse=True)

    if verbose and not results:
        print("  [⚠️ 未命中任何页面]")

    return results


def format_wiki_context(results: list[dict]) -> str:
    """将搜索结果格式化为上下文——返回完整 Wiki 页面"""
    parts = []
    for r in results:
        source = r["source"]
        layer = r.get("match_layer", "unknown")
        parts.append(f"[Wiki 页面: {source} (匹配: {layer})]\n{r['content']}")
    return "\n\n{'='*60}\n\n".join(parts)


if __name__ == "__main__":
    # 测试各种查询
    test_queries = [
        "胡桃的元素爆发是什么？",
        "玉璋护盾有什么特点？",
        "谁是草之神？",
        "蝶引来生是什么技能？",
        "金石共命是什么命座效果？",
        "哪些角色使用长柄武器？",
        "火元素角色有哪些？",
        "芙宁娜的一命有什么效果？",
    ]

    for q in test_queries:
        print(f"\n{'='*50}")
        print(f"查询: {q}")
        results = search(q, verbose=True)
        for r in results:
            print(f"  → [{r['source']}] layer={r['match_layer']} score={r['score']:.1f}")
            print(f"    内容前80字: {r['content'][:80].replace(chr(10), ' ')}...")