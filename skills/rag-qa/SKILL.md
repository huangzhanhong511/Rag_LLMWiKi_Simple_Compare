---
name: rag-qa
description: >
  在已构建的 LLM Wiki 知识库中通过 4 层匹配检索信息并回答问题。
  支持精确匹配、别名匹配、模糊匹配和语义匹配，适用于知识库问答场景。
license: MIT
metadata:
  author: RagDeepTry
  version: "1.0"
compatibility: >
  Python 3.10+. Requires a pre-built Wiki knowledge base (use build-llm-wiki skill first).
  LLM API required for answer generation.
---

# RAG QA — Wiki 知识库检索问答

基于已构建的 LLM Wiki 知识库进行精确检索和智能问答。

## When to use this skill

当你需要：
- 在已构建的 Wiki 知识库中**检索**特定信息
- 基于 Wiki 知识库**回答用户问题**（检索增强生成）
- 验证某个事实是否在知识库中存在

**前提**：需要先使用 `build-llm-wiki` skill 构建知识库。

## Input

| 参数 | 必填 | 说明 |
|------|------|------|
| `query` / `question` | ✅ | 检索查询或用户问题 |
| `wiki_dir` | ✅ | Wiki 目录路径 |
| `index_path` | ✅ | 索引文件路径（`wiki_index.json`） |

## How it works

### 4 层匹配检索

1. **精确匹配** — 查询完全匹配倒排索引中的某个 key
2. **别名匹配** — 查询匹配某个实体的别名列表
3. **模糊匹配** — 基于编辑距离和子串包含的近似匹配
4. **语义匹配** — 基于关键词提取的语义级匹配

### 问答流程

1. 使用 4 层检索定位相关 Wiki 页面
2. 提取页面中与问题最相关的段落
3. 将检索结果作为上下文，调用 LLM 生成答案
4. 答案附带来源引用

## Scripts

| 脚本 | 说明 |
|------|------|
| `scripts/searcher.py` | 4 层匹配检索引擎 |
| `scripts/qa.py` | 基于检索的问答引擎 |

## Usage

```python
from scripts.searcher import search
from scripts.qa import ask

# 检索
results = search(query="钟离的元素爆发", wiki_dir="./wiki", index_path="./wiki_index.json")

# 问答
answer = ask(question="钟离的元素爆发叫什么？", wiki_dir="./wiki", index_path="./wiki_index.json")
```

## References

检索算法的详细说明见 `references/search_algorithm.md`。