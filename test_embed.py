"""
Embedding 模型加载测试 - 逐步排查内存问题
在终端运行: source venv/bin/activate && python test_embed.py
"""
import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import time
import resource
import subprocess
import sys

def get_rss_mb():
    """当前进程 RSS (MB)"""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)

def get_swap():
    """系统 swap 使用量"""
    try:
        out = subprocess.check_output(['sysctl', 'vm.swapusage'], text=True).strip()
        # 提取 used = xxxM
        for i, part in enumerate(out.split()):
            if part == 'used':
                return out.split()[i+2]  # "xxxM"
        return out
    except:
        return "?"

def step(num, msg):
    t = time.time()
    swap = get_swap()
    rss = get_rss_mb()
    print(f"[{num}] {msg}")
    print(f"    RSS: {rss:.0f} MB | Swap used: {swap} | Time: {time.strftime('%H:%M:%S')}")
    sys.stdout.flush()
    return t

print("=" * 55)
print("  Embedding 模型加载测试")
print("  模型: shibing624/text2vec-base-chinese")
print("=" * 55)
print()

t0 = step(0, "启动 Python")

step(1, "import torch ...")
t1 = time.time()
import torch
print(f"    ✓ 完成 ({time.time()-t1:.1f}s)")
sys.stdout.flush()

step(2, "import SentenceTransformer ...")
t2 = time.time()
from sentence_transformers import SentenceTransformer
print(f"    ✓ 完成 ({time.time()-t2:.1f}s)")
sys.stdout.flush()

step(3, "加载模型 (从本地缓存) ...")
t3 = time.time()
model = SentenceTransformer('shibing624/text2vec-base-chinese', device='cpu')
print(f"    ✓ 完成 ({time.time()-t3:.1f}s)")
sys.stdout.flush()

step(4, "encode 一句话: '芙宁娜是枫丹的水神' ...")
t4 = time.time()
emb = model.encode(['芙宁娜是枫丹的水神'], normalize_embeddings=True)
print(f"    ✓ 完成 ({time.time()-t4:.1f}s)")
print(f"    向量维度: {emb.shape}, 前3维: {emb[0][:3]}")
sys.stdout.flush()

step(5, "encode 30 句话 (模拟全量 chunks) ...")
t5 = time.time()
texts = [f"测试文本 {i}: 这是一段关于原神角色的描述" for i in range(30)]
embs = model.encode(texts, batch_size=8, normalize_embeddings=True)
print(f"    ✓ 完成 ({time.time()-t5:.1f}s)")
print(f"    30个向量: {embs.shape}")
sys.stdout.flush()

step(6, "释放模型 ...")
del model
import gc
gc.collect()
print(f"    ✓ 释放完成")
sys.stdout.flush()

step(7, "最终状态")
total = time.time() - t0
print(f"\n{'=' * 55}")
print(f"  ✅ 全部完成！总耗时: {total:.1f}s")
print(f"{'=' * 55}")