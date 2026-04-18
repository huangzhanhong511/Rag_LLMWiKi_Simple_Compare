"""
Wiki 向量索引构建 - 独立脚本 (和 test_embed.py 同级)
运行: source venv/bin/activate && HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python build_index.py
"""
import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import time
import resource
import subprocess
import sys
import gc
import json
import glob

WIKI_DIR = "data/wiki"
INDEX_FILE = "data/wiki_index.json"
EMBED_MODEL = "shibing624/text2vec-base-chinese"


def get_rss_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)

def get_swap():
    try:
        out = subprocess.check_output(['sysctl', 'vm.swapusage'], text=True).strip()
        for i, part in enumerate(out.split()):
            if part == 'used':
                return out.split()[i + 2]
        return out
    except:
        return "?"

def step(num, msg):
    rss = get_rss_mb()
    swap = get_swap()
    print(f"[{num}] {msg}")
    print(f"    RSS: {rss:.0f} MB | Swap used: {swap} | Time: {time.strftime('%H:%M:%S')}")
    sys.stdout.flush()
    return time.time()


def chunk_wiki_page(name, content, chunk_size=500, overlap=100):
    sections = []
    current_section = ""
    current_title = "概述"
    for line in content.split("\n"):
        if line.startswith("## "):
            if current_section.strip():
                sections.append((current_title, current_section.strip()))
            current_title = line.replace("## ", "").strip()
            current_section = line + "\n"
        elif line.startswith("### "):
            if current_section.strip():
                sections.append((current_title, current_section.strip()))
            current_title = line.replace("### ", "").strip()
            current_section = line + "\n"
        else:
            current_section += line + "\n"
    if current_section.strip():
        sections.append((current_title, current_section.strip()))

    chunks = []
    for title, text in sections:
        if len(text) <= chunk_size:
            chunks.append({"source": name, "section": title, "text": text})
        else:
            start = 0
            while start < len(text):
                end = min(start + chunk_size, len(text))
                chunks.append({"source": name, "section": title, "text": text[start:end]})
                if end == len(text):
                    break
                start = end - overlap
    return chunks


# ═══════════════════════════════════════════════════
print("=" * 55)
print("  🔨 Wiki 向量索引构建")
print(f"  模型: {EMBED_MODEL}")
print("=" * 55)
print()

t_total = step(0, "启动 Python")

# ── 步骤 1: 读取 Wiki ──
t1 = step(1, "读取 Wiki 文件并切片...")
wiki_files = sorted(glob.glob(os.path.join(WIKI_DIR, "*.md")))
all_chunks = []
for filepath in wiki_files:
    name = os.path.basename(filepath).replace(".md", "")
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    chunks = chunk_wiki_page(name, content)
    all_chunks.extend(chunks)
    print(f"    {name}: {len(chunks)} chunks")
    sys.stdout.flush()
print(f"    ✓ 共 {len(all_chunks)} chunks ({time.time()-t1:.1f}s)")
sys.stdout.flush()

# ── 步骤 2: import torch ──
step(2, "import torch ...")
t2 = time.time()
import torch
print(f"    ✓ 完成 ({time.time()-t2:.1f}s)")
sys.stdout.flush()

# ── 步骤 3: import SentenceTransformer ──
step(3, "import SentenceTransformer ...")
t3 = time.time()
from sentence_transformers import SentenceTransformer
print(f"    ✓ 完成 ({time.time()-t3:.1f}s)")
sys.stdout.flush()

# ── 步骤 4: 加载模型 ──
step(4, "加载模型 (从本地缓存) ...")
t4 = time.time()
model = SentenceTransformer(EMBED_MODEL, device="cpu")
print(f"    ✓ 完成 ({time.time()-t4:.1f}s)")
sys.stdout.flush()

# ── 步骤 5: 编码 ──
step(5, f"编码 {len(all_chunks)} 个 chunks ...")
t5 = time.time()
import numpy as np
texts = [c["text"] for c in all_chunks]
embeddings = model.encode(texts, batch_size=8, show_progress_bar=True, normalize_embeddings=True)
print(f"    ✓ 完成 ({time.time()-t5:.1f}s), 向量维度: {embeddings.shape}")
sys.stdout.flush()

# ── 步骤 6: 释放模型 ──
step(6, "释放模型 ...")
del model
gc.collect()
print(f"    ✓ 释放完成")
sys.stdout.flush()

# ── 步骤 7: 写入 JSON ──
step(7, "写入索引文件 ...")
t7 = time.time()
index_data = []
for chunk, emb in zip(all_chunks, embeddings):
    index_data.append({
        "source": chunk["source"],
        "section": chunk["section"],
        "text": chunk["text"],
        "embedding": emb.tolist(),
    })

os.makedirs(os.path.dirname(INDEX_FILE), exist_ok=True)
with open(INDEX_FILE, "w", encoding="utf-8") as f:
    json.dump(index_data, f, ensure_ascii=False, indent=2)

file_size = os.path.getsize(INDEX_FILE) / 1024
print(f"    ✓ 完成 ({time.time()-t7:.1f}s)")
sys.stdout.flush()

# ── 完成 ──
step(8, "最终状态")
total = time.time() - t_total
print(f"\n{'=' * 55}")
print(f"  ✅ 索引构建完成！总耗时: {total:.1f}s")
print(f"     页面: {len(wiki_files)}")
print(f"     Chunks: {len(index_data)}")
print(f"     向量维度: {embeddings.shape[1]}")
print(f"     存储: {INDEX_FILE} ({file_size:.1f} KB)")
print(f"{'=' * 55}")