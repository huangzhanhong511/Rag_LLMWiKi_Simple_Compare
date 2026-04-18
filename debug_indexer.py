"""带内存监控的索引构建 - 追踪每一步的 RSS 和 swap"""
import os
import gc
import glob
import shutil
import subprocess
import resource
import requests
import chromadb

WIKI_DIR = "data/wiki"
CHROMA_DIR = "data/wiki_chroma_db"
COLLECTION_NAME = "wiki_pages"
OLLAMA_URL = "http://localhost:11434"
EMBED_MODEL = "nomic-embed-text"


def get_rss_mb():
    """当前进程 RSS (MB)"""
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_maxrss / (1024 * 1024)


def get_swap_mb():
    """系统 swap 使用量 (MB)"""
    try:
        out = subprocess.check_output(["sysctl", "vm.swapusage"], text=True)
        # vm.swapusage: total = 2048.00M  used = 910.50M  free = 1137.50M
        for part in out.split():
            if part.endswith("M") and "used" in out[:out.index(part)]:
                return float(part.rstrip("M"))
    except Exception:
        pass
    return -1


def log(step):
    rss = get_rss_mb()
    swap = get_swap_mb()
    print(f"  [RSS={rss:6.1f}MB | Swap={swap:7.1f}MB] {step}")


def ollama_embed(text):
    resp = requests.post(
        f"{OLLAMA_URL}/api/embed",
        json={"model": EMBED_MODEL, "input": text},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["embeddings"][0]


def chunk_text(name, content, chunk_size=500, overlap=100):
    chunks = []
    sections = []
    cur_section = ""
    cur_title = "概述"
    for line in content.split("\n"):
        if line.startswith("## "):
            if cur_section.strip():
                sections.append((cur_title, cur_section.strip()))
            cur_title = line.replace("## ", "").strip()
            cur_section = line + "\n"
        elif line.startswith("### "):
            if cur_section.strip():
                sections.append((cur_title, cur_section.strip()))
            cur_title = line.replace("### ", "").strip()
            cur_section = line + "\n"
        else:
            cur_section += line + "\n"
    if cur_section.strip():
        sections.append((cur_title, cur_section.strip()))

    for title, text in sections:
        if len(text) <= chunk_size:
            chunks.append({"source": name, "section": title, "text": text})
        else:
            start = 0
            while start < len(text):
                end = min(start + chunk_size, len(text))
                chunks.append({"source": name, "section": title, "text": text[start:end]})
                start = end - overlap
    return chunks


print("=" * 60)
print("🔍 带内存监控的索引构建")
print("=" * 60)

log("启动")

# 卸载大模型
requests.post(f"{OLLAMA_URL}/api/generate", json={"model": "gemma3", "keep_alive": 0}, timeout=10)
log("卸载 gemma3")

# 清理旧索引
if os.path.exists(CHROMA_DIR):
    shutil.rmtree(CHROMA_DIR)
log("清理旧索引")

# 初始化 ChromaDB
client = chromadb.PersistentClient(path=CHROMA_DIR)
collection = client.create_collection(name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"})
log("ChromaDB 初始化")

# 获取文件
wiki_files = sorted(glob.glob(os.path.join(WIKI_DIR, "*.md")))
print(f"\n📄 发现 {len(wiki_files)} 个文件\n")

chunk_id = 0
total = 0

for filepath in wiki_files:
    name = os.path.basename(filepath).replace(".md", "")

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    chunks = chunk_text(name, content)
    log(f"{name}: 读取+切片 → {len(chunks)} chunks")

    for i, chunk in enumerate(chunks):
        emb = ollama_embed(chunk["text"])
        log(f"  {name}[{i}] 编码完成 (dim={len(emb)})")

        collection.add(
            ids=[f"wiki_{chunk_id}"],
            documents=[chunk["text"]],
            metadatas=[{"source": chunk["source"], "section": chunk["section"]}],
            embeddings=[emb],
        )
        log(f"  {name}[{i}] 写入 ChromaDB")
        chunk_id += 1

    total += len(chunks)
    del content, chunks
    gc.collect()
    log(f"{name}: 清理后")
    print()

# 卸载 embedding 模型
requests.post(f"{OLLAMA_URL}/api/generate", json={"model": EMBED_MODEL, "keep_alive": 0}, timeout=10)
log("卸载 nomic-embed-text")

print(f"\n✅ 完成！共 {total} chunks")
log("结束")