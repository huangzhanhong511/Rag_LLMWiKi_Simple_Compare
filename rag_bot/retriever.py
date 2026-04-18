"""
RAG 检索模块
从 ChromaDB 中检索与查询最相关的文档片段

支持两种模式：
  1. 基础模式：直接返回 top-k chunks
  2. Small-to-Big 模式：用小 chunk 检索，回溯到完整父文档返回
"""

import os
import chromadb
from shared.llm_client import embed, DEFAULT_EMBED_MODEL

CHROMA_DIR = "data/chroma_db"
PARENT_DOC_DIR = "data/raw/characters"  # 父文档目录（完整 Markdown）
COLLECTION_NAME = "genshin_wiki"
TOP_K = 5


def get_collection(chroma_dir: str = CHROMA_DIR):
    """获取 ChromaDB 集合"""
    client = chromadb.PersistentClient(path=chroma_dir)
    return client.get_collection(name=COLLECTION_NAME)


def retrieve(query: str, top_k: int = TOP_K, chroma_dir: str = CHROMA_DIR) -> list[dict]:
    """
    检索与查询最相关的文档片段

    Args:
        query: 用户查询
        top_k: 返回结果数量
        chroma_dir: ChromaDB 存储路径

    Returns:
        检索结果列表，每个结果包含 text, source, section, distance
    """
    collection = get_collection(chroma_dir)

    # 生成查询向量
    query_embedding = embed(query)

    # 检索
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
    )

    # 格式化结果
    retrieved = []
    for i in range(len(results["ids"][0])):
        retrieved.append({
            "text": results["documents"][0][i],
            "source": results["metadatas"][0][i]["source"],
            "section": results["metadatas"][0][i]["section"],
            "distance": results["distances"][0][i] if results.get("distances") else None,
        })

    return retrieved


def _load_parent_doc(source: str, parent_dir: str = PARENT_DOC_DIR) -> str:
    """
    根据 chunk 的 source 字段加载完整父文档。
    Small-to-Big 的核心：小 chunk → 完整文档。
    """
    filepath = os.path.join(parent_dir, f"{source}.md")
    if not os.path.exists(filepath):
        return ""
    with open(filepath, "r", encoding="utf-8") as f:
        return f.read()


def retrieve_small_to_big(
    query: str,
    top_k: int = TOP_K,
    chroma_dir: str = CHROMA_DIR,
    parent_dir: str = PARENT_DOC_DIR,
) -> list[dict]:
    """
    Small-to-Big 检索：
      1. 用小 chunk 做向量检索（精准匹配）
      2. 根据 chunk 的 source 回溯到完整父文档（信息完整）
      3. 去重：同一个父文档只返回一次

    Returns:
        检索结果列表，每个结果包含：
        - text: 完整父文档内容
        - source: 文档名
        - match_chunks: 命中的小 chunk 数量（检索置信度指标）
        - min_distance: 最小向量距离（最佳匹配度）
    """
    # Step 1: 用小 chunk 做向量检索
    chunk_results = retrieve(query, top_k=top_k, chroma_dir=chroma_dir)

    # Step 2: 按 source 分组，统计每个父文档的命中情况
    parent_hits: dict[str, dict] = {}
    for r in chunk_results:
        src = r["source"]
        if src not in parent_hits:
            parent_hits[src] = {
                "match_chunks": 0,
                "min_distance": float("inf"),
                "sections": [],
            }
        parent_hits[src]["match_chunks"] += 1
        if r["distance"] is not None:
            parent_hits[src]["min_distance"] = min(
                parent_hits[src]["min_distance"], r["distance"]
            )
        parent_hits[src]["sections"].append(r["section"])

    # Step 3: 按命中 chunk 数 + 最小距离排序，加载完整父文档
    ranked = sorted(
        parent_hits.items(),
        key=lambda x: (-x[1]["match_chunks"], x[1]["min_distance"]),
    )

    results = []
    for source, info in ranked:
        parent_text = _load_parent_doc(source, parent_dir)
        if parent_text:
            results.append({
                "text": parent_text,
                "source": source,
                "match_chunks": info["match_chunks"],
                "min_distance": info["min_distance"],
                "sections": list(set(info["sections"])),
            })

    return results


def format_context(results: list[dict]) -> str:
    """将检索结果格式化为上下文字符串"""
    parts = []
    for i, r in enumerate(results, 1):
        source = r["source"]
        section = r.get("section", "")
        if section:
            parts.append(f"[来源: {source} / {section}]\n{r['text']}")
        else:
            parts.append(f"[来源: {source}]\n{r['text']}")
    return "\n\n---\n\n".join(parts)


def format_context_s2b(results: list[dict]) -> str:
    """将 Small-to-Big 检索结果格式化为上下文"""
    parts = []
    for r in results:
        source = r["source"]
        chunks = r.get("match_chunks", 0)
        parts.append(f"[来源: {source} (命中 {chunks} 个片段)]\n{r['text']}")
    return "\n\n{'='*60}\n\n".join(parts)


if __name__ == "__main__":
    # 测试两种模式
    query = "胡桃的元素爆发是什么"

    print(f"查询: {query}\n")
    print("=" * 50)
    print("📦 基础模式 (chunks)")
    print("=" * 50)
    results = retrieve(query)
    for i, r in enumerate(results, 1):
        print(f"  [{i}] {r['source']}/{r['section']} (距离: {r['distance']:.4f})")
        print(f"      {r['text'][:80]}...")

    print()
    print("=" * 50)
    print("📖 Small-to-Big 模式 (完整文档)")
    print("=" * 50)
    s2b_results = retrieve_small_to_big(query)
    for i, r in enumerate(s2b_results, 1):
        print(f"  [{i}] {r['source']} (命中 {r['match_chunks']} chunks, 最近距离: {r['min_distance']:.4f})")
        print(f"      内容前80字: {r['text'][:80].replace(chr(10), ' ')}...")
