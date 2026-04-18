---
name: build-llm-wiki
description: >
  将任意知识文档（MD/TXT/PDF/URL/GitHub链接）通过 Karpathy 5-Pass 无损蒸馏生成结构化 Wiki 知识库，
  自动构建多维倒排索引（含 LLM 自动别名生成），支持精确检索和问答。
  适用于需要从原始文档构建可检索知识库的场景。
license: MIT
metadata:
  author: RagDeepTry
  version: "1.0"
compatibility: >
  Python 3.10+, requires pdfplumber, beautifulsoup4, requests, pyyaml.
  LLM API required (OpenAI / Azure / Ollama).
allowed-tools: execute_command read_file write_to_file replace_in_file search_files list_files
---

# Build LLM Wiki

将任意知识文档通过 5-Pass 无损蒸馏生成结构化 Wiki 知识库。

## When to use this skill

当你需要：
- 将一批知识文档（MD/TXT/PDF/URL）转化为结构化、可检索的 Wiki 知识库
- 自动生成多维索引（实体名、别名、关键词、属性、关系）
- 确保原始信息**零丢失**（覆盖率 ≥ 95%）

## Input

| 参数 | 必填 | 说明 |
|------|------|------|
| `source_dir` | ✅ | 知识文档所在目录路径 |
| `output_dir` | ❌ | Wiki 输出目录（默认: `{source_dir}_wiki_output`） |
| `domain_hint` | ❌ | 领域提示（如"游戏角色百科"、"API文档"） |
| `file_patterns` | ❌ | 文件匹配模式（默认: `["*.md", "*.txt"]`） |

## Output

- `wiki_dir/` — 生成的 Wiki 页面目录（每个源文档对应一个 `.md` 页面）
- `wiki_index.json` — 多维倒排索引文件
- `manifest.json` — 构建清单
- `build_report.txt` — 构建报告（覆盖率、索引统计等）

## Steps

### Step 1: 扫描知识源

扫描指定路径，自动识别并加载 MD/TXT/PDF/URL 等格式的知识文档，输出统一格式的文档列表。

支持的格式：Markdown、纯文本、PDF、URL 列表、网页链接、GitHub 链接、Wiki 链接。

**工具**: `scripts/source_loader.py` → `load_sources(source_dir, file_patterns, recursive)`

详细说明见 `references/01_scan_sources.md`。

### Step 2: 领域分析

采样分析文档内容，自动推断领域特征、Wiki 结构模板、索引维度。不同领域（游戏百科 vs API 文档 vs 产品手册）会自动适配不同的蒸馏策略。

**工具**: `scripts/distiller.py` → `analyze_domain(documents, sample_count)`

详细说明见 `references/02_analyze_domain.md`。

### Step 3: 无损蒸馏 (5-Pass)

对每个文档执行 Karpathy 5-Pass 蒸馏流程：

1. **Pass 1** — 逐条事实提取（Exhaustive Fact Extraction）
2. **Pass 2** — Wiki 正文生成（Wiki Generation）
3. **Pass 3** — 双向审查修正（Bidirectional Review）
4. **Pass 4** — FAQ 生成（FAQ Generation）
5. **Pass 5** — 覆盖率验证（Coverage Verification）

核心原则：原始文档中的每一条信息都必须保留在 Wiki 中，不允许丢失。

**工具**: `scripts/distiller.py` → `distill_document(raw_content, name, domain_config, output_dir)`

详细说明见 `references/03_distill.md`。

### Step 4: 自动构建索引

用 LLM structured output 从每个 Wiki 页面自动提取索引条目（实体名、别名、关键词、子实体、属性、关系），构建多维倒排索引。

所有索引（包括别名）完全由 LLM 自动生成，无需手动维护。

**工具**:
- `scripts/indexer.py` → `build_page_index(wiki_content, page_name)`
- `scripts/indexer.py` → `build_inverted_index(page_indexes, output_path)`

详细说明见 `references/04_build_index.md`。

### Step 5: 验证与报告

验证索引质量、统计覆盖率、输出构建报告。

检查项目：完整性验证、索引质量验证、覆盖率汇总、检索测试。

**工具**: `scripts/verify.py` → `verify_build(wiki_dir, index_path)`

详细说明见 `references/05_verify.md`。

## Quick Start

```bash
# 一键执行完整流程
python skills/build-llm-wiki/scripts/pipeline.py --source-dir /path/to/docs

# 指定输出目录和领域提示
python skills/build-llm-wiki/scripts/pipeline.py \
  --source-dir /path/to/docs \
  --output-dir /path/to/output \
  --domain-hint "游戏角色百科"
```

## Scripts

| 脚本 | 说明 |
|------|------|
| `scripts/pipeline.py` | 主编排脚本，一键执行完整流程 |
| `scripts/source_loader.py` | 文档加载工具 |
| `scripts/llm_backend.py` | LLM 后端封装（OpenAI/Azure/Ollama） |
| `scripts/distiller.py` | 领域分析 + 5-Pass 蒸馏 |
| `scripts/indexer.py` | 索引构建（页面索引 + 倒排索引） |
| `scripts/searcher.py` | 4 层匹配检索引擎 |
| `scripts/qa.py` | 基于检索的问答引擎 |
| `scripts/verify.py` | 构建验证与报告生成 |

## References

| 文档 | 说明 |
|------|------|
| `references/01_scan_sources.md` | 扫描知识源详解 |
| `references/02_analyze_domain.md` | 领域分析详解 |
| `references/03_distill.md` | 5-Pass 无损蒸馏流程详解 |
| `references/04_build_index.md` | 自动索引构建详解 |
| `references/05_verify.md` | 验证与报告详解 |

## Prerequisites

- LLM API 可用（支持 OpenAI / Azure / Ollama 等）
- `source_dir` 路径存在且包含知识文档
- Python 依赖已安装：`pdfplumber`, `beautifulsoup4`, `requests`, `pyyaml`