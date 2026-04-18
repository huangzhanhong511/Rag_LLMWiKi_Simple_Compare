"""
RAG 索引构建模块
加载 Markdown 文档 → 切分 chunks → 存入 ChromaDB 向量数据库
"""

import os
import glob
import chromadb
from shared.llm_client import embed_batch, DEFAULT_EMBED_MODEL

# 配置
DATA_DIR = "data/raw/characters"
CHROMA_DIR = "data/chroma_db"
COLLECTION_NAME = "genshin_wiki"
CHUNK_SIZE = 300  # 每个 chunk 大约 300 字符
CHUNK_OVERLAP = 50  # chunk 之间重叠 50 字符


def load_documents(data_dir: str = DATA_DIR) -> list[dict]:
    """加载所有 Markdown 文件"""
    docs = []
    for filepath in sorted(glob.glob(os.path.join(data_dir, "*.md"))):
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        filename = os.path.basename(filepath).replace(".md", "")
        docs.append({
            "filename": filename,
            "filepath": filepath,
            "content": content,
        })
    print(f"📄 加载了 {len(docs)} 个文档")
    return docs


def split_into_chunks(text: str, filename: str,
                      chunk_size: int = CHUNK_SIZE,
                      overlap: int = CHUNK_OVERLAP) -> list[dict]:
    """
    将文本按段落和大小切分为 chunks
    优先按段落切分，如果段落太长则按字符数切分
    """
    paragraphs = text.split("\n\n")
    chunks = []
    current_chunk = ""
    current_section = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # 记录当前 section 标题
        if para.startswith("#"):
            current_section = para.lstrip("#").strip()

        # 如果加入后超过 chunk_size，先保存当前 chunk
        if len(current_chunk) + len(para) > chunk_size and current_chunk:
            chunks.append({
                "text": current_chunk.strip(),
                "source": filename,
                "section": current_section,
            })
            # 保留重叠部分
            if len(current_chunk) > overlap:
                current_chunk = current_chunk[-overlap:] + "\n\n" + para
            else:
                current_chunk = para
        else:
            current_chunk = current_chunk + "\n\n" + para if current_chunk else para

    # 最后一个 chunk
    if current_chunk.strip():
        chunks.append({
            "text": current_chunk.strip(),
            "source": filename,
            "section": current_section,
        })

    return chunks


def build_index(data_dir: str = DATA_DIR, chroma_dir: str = CHROMA_DIR):
    """构建 ChromaDB 向量索引"""
    print("=" * 50)
    print("🔨 构建 RAG 向量索引")
    print("=" * 50)

    # 1. 加载文档
    docs = load_documents(data_dir)
    if not docs:
        print("❌ 没有找到文档")
        return

    # 2. 切分 chunks
    all_chunks = []
    for doc in docs:
        chunks = split_into_chunks(doc["content"], doc["filename"])
        all_chunks.extend(chunks)
        print(f"  {doc['filename']}: {len(chunks)} 个 chunks")

    print(f"\n📦 总计 {len(all_chunks)} 个 chunks")

    # 3. 生成 embeddings
    print("🧮 生成向量嵌入...")
    texts = [c["text"] for c in all_chunks]

    # 分批处理避免内存问题
    batch_size = 20
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        embeddings = embed_batch(batch)
        all_embeddings.extend(embeddings)
        print(f"  嵌入进度: {min(i + batch_size, len(texts))}/{len(texts)}")

    # 4. 存入 ChromaDB
    print("💾 存入 ChromaDB...")
    client = chromadb.PersistentClient(path=chroma_dir)

    # 删除旧集合（如果存在）
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass

    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"description": "原神 Wiki RAG 索引"}
    )

    # 插入数据
    ids = [f"chunk_{i}" for i in range(len(all_chunks))]
    metadatas = [{"source": c["source"], "section": c["section"]} for c in all_chunks]

    collection.add(
        ids=ids,
        documents=texts,
        embeddings=all_embeddings,
        metadatas=metadatas,
    )

    print(f"\n✅ 索引构建完成！")
    print(f"   文档数: {len(docs)}")
    print(f"   Chunks: {len(all_chunks)}")
    print(f"   存储位置: {chroma_dir}")
    return collection


if __name__ == "__main__":
    build_index()