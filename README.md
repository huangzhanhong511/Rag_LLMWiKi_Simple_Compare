# RagDeepTry — LLM Wiki vs RAG 对比实验

## 项目简介

本项目对比两种知识问答方案的效果：

| 方案 | 核心思路 | 检索方式 |
|------|---------|---------|
| **LLM Wiki** | 用 LLM 将原始资料蒸馏为结构化 Wiki + 倒排索引 | 关键词/别名精确匹配 → 整页注入 |
| **RAG** | 将原始资料向量化（embedding），存入向量数据库 | 语义相似度检索 → chunk 注入 |

灵感来源：[Karpathy "LLM OS" 蒸馏理念](https://x.com/karpathy)

## Agent Skills

本项目采用 [Agent Skills](https://agentskills.io) 开放格式组织核心能力，Agent 可自动发现和加载：

| Skill | 说明 | 入口 |
|-------|------|------|
| **build-llm-wiki** | 将知识文档通过 5-Pass 无损蒸馏生成 Wiki 知识库 | `skills/build-llm-wiki/SKILL.md` |
| **rag-qa** | 在 Wiki 知识库中 4 层匹配检索 + 问答 | `skills/rag-qa/SKILL.md` |

## 快速开始

### 1. 环境准备

```bash
pip install -r requirements.txt

# 配置 LLM（选择一种）
export LLM_PROVIDER=openai        # openai / azure / ollama / gen-ai-hub
export LLM_MODEL=gpt-4o
export OPENAI_API_KEY=sk-xxx
```

### 2. 一键构建 LLM Wiki

```bash
# 将 docs/ 目录下的知识文档构建为 Wiki 知识库
python skills/build-llm-wiki/scripts/pipeline.py --source-dir docs/ --domain-hint "原神角色百科"

# 指定输出目录
python skills/build-llm-wiki/scripts/pipeline.py \
  --source-dir docs/ \
  --output-dir wiki_output/ \
  --domain-hint "游戏角色百科"
```

### 3. 问答测试

```python
from skills.rag_qa.scripts.qa import WikiQA

qa = WikiQA(wiki_dir="wiki_output/pages")
print(qa.chat("钟离的元素战技叫什么？"))
```

## 项目结构

```
RagDeepTry/
├── skills/                           # 🔥 Agent Skills（agentskills.io 格式）
│   ├── build-llm-wiki/               # Skill: LLM Wiki 知识库构建
│   │   ├── SKILL.md                  # 入口：元数据 + 指令
│   │   ├── scripts/                  # 可执行脚本
│   │   │   ├── pipeline.py           # 主编排（一键执行）
│   │   │   ├── source_loader.py      # 多源文档加载器
│   │   │   ├── llm_backend.py        # 可插拔 LLM 后端
│   │   │   ├── distiller.py          # 5-Pass 无损蒸馏器
│   │   │   ├── indexer.py            # LLM 驱动自动索引
│   │   │   ├── searcher.py           # 倒排索引检索器
│   │   │   ├── qa.py                 # Wiki 问答引擎
│   │   │   └── verify.py            # 构建验证工具
│   │   └── references/               # 参考文档
│   │       ├── 01_scan_sources.md    # 扫描知识源详解
│   │       ├── 02_analyze_domain.md  # 领域分析详解
│   │       ├── 03_distill.md         # 5-Pass 蒸馏详解
│   │       ├── 04_build_index.md     # 索引构建详解
│   │       └── 05_verify.md          # 验证详解
│   │
│   └── rag-qa/                       # Skill: RAG 检索问答
│       ├── SKILL.md                  # 入口：元数据 + 指令
│       ├── scripts/                  # 可执行脚本
│       │   ├── searcher.py           # 4 层匹配检索
│       │   └── qa.py                 # 问答引擎
│       └── references/               # 参考文档
│           └── search_algorithm.md   # 检索算法详解
│
├── llmwiki_bot/                      # 原有 LLM Wiki 实现
├── rag_bot/                          # RAG 方案实现
├── evaluate/                         # 对比评估
├── scraper/                          # 数据采集
└── shared/                           # 共享模块
```

## LLM Wiki 构建流程

```
原始文档 → Step 1: 扫描加载 → Step 2: 领域分析 → Step 3: 5-Pass 蒸馏 → Step 4: 自动索引 → Step 5: 验证
                                                         ↓
                                                 高质量 Wiki 页面
                                                 + 倒排索引
                                                 + 构建报告
```

### 5-Pass 无损蒸馏

| Pass | 名称 | 作用 |
|------|------|------|
| 1 | 逐条事实提取 | 从原始文档提取每一条事实，编号列表 |
| 2 | Wiki 正文生成 | 基于事实列表生成结构化 Wiki 页面 |
| 3 | 双向审查修正 | 原始→Wiki 遗漏检查 + Wiki→原始 编造检查 |
| 4 | FAQ 生成 | 自动生成常见问答，增强可检索性 |
| 5 | 覆盖率验证 | 逐条验证事实覆盖率，目标 ≥95% |

### 自动索引

- LLM 自动提取：实体名、别名、关键词、属性、关系
- 构建倒排索引：任何术语 → 对应 Wiki 页面
- 别名推断：LLM 不仅提取显式名称，还推断常见叫法

## 支持的 LLM 后端

| 后端 | LLM_PROVIDER | 说明 |
|------|-------------|------|
| OpenAI | `openai` | GPT-4o / GPT-4 / GPT-3.5 |
| Azure OpenAI | `azure` | 企业级 Azure 部署 |
| Ollama | `ollama` | 本地部署（Llama/Mistral 等） |
| SAP gen-ai-hub | `gen-ai-hub` | SAP 企业 AI 代理 |
| 其他 OpenAI 兼容 | 任意值 | vLLM / LiteLLM 等 |

## 支持的文档格式

- Markdown (.md)
- 纯文本 (.txt)
- PDF (.pdf)
- URL 列表 (.urls) — 自动抓取网页
- GitHub 链接 — 获取 raw 内容
- Wiki 页面 — 提取正文

## 领域自适应

系统会自动分析文档特征，推断：
- 领域描述和实体类型
- Wiki 页面结构模板
- 事实提取维度
- 索引维度和属性字段

无需手动配置，即可适应任何知识领域。