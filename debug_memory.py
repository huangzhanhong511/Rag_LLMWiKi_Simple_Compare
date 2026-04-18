"""内存诊断：追踪每一步的 RSS 内存"""
import os
import gc
import glob
import resource


def get_rss_mb():
    """获取当前进程 RSS 内存（MB）"""
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_maxrss / (1024 * 1024)  # macOS ru_maxrss 是 bytes


def log_mem(step: str):
    print(f"  [{get_rss_mb():7.1f} MB] {step}")


print("=" * 60)
print("🔍 内存诊断")
print("=" * 60)

log_mem("启动")

# Step 1: import sentence_transformers
print("\n--- Step 1: import sentence_transformers ---")
from sentence_transformers import SentenceTransformer
log_mem("import 完成")

# Step 2: 加载模型
print("\n--- Step 2: 加载模型 ---")
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
log_mem("模型加载完成")

# Step 3: import chromadb
print("\n--- Step 3: import chromadb ---")
import chromadb
log_mem("chromadb import 完成")

# Step 4: 逐页处理
print("\n--- Step 4: 逐页编码 ---")
wiki_files = sorted(glob.glob("data/wiki/*.md"))
print(f"  共 {len(wiki_files)} 个文件")

import torch

for filepath in wiki_files:
    name = os.path.basename(filepath).replace(".md", "")
    
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    log_mem(f"读取 {name} ({len(content)} chars)")
    
    # 简单切片（每 500 字符）
    chunks = [content[i:i+500] for i in range(0, len(content), 400)]
    log_mem(f"切片 {len(chunks)} chunks")
    
    # 编码
    embeddings = model.encode(chunks, show_progress_bar=False, batch_size=2)
    log_mem(f"编码完成 shape={embeddings.shape}")
    
    # 清理
    del content, chunks, embeddings
    gc.collect()
    if hasattr(torch, 'mps') and torch.backends.mps.is_available():
        torch.mps.empty_cache()
    
    log_mem(f"清理后")
    print()

log_mem("全部完成")
print("\n✅ 诊断结束")