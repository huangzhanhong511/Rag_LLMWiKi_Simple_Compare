# Step 3: 无损蒸馏 (5-Pass)

## 目标
对每个知识文档执行 Karpathy 无损蒸馏流程，将原始内容转化为高质量、结构化的 Wiki 页面。
**核心原则：原始文档中的每一条信息都必须保留在 Wiki 中，不允许丢失。**

## 5-Pass 蒸馏流程

### Pass 1: 逐条事实提取（Exhaustive Fact Extraction）

**目标**：从原始文档中逐条提取每一个事实，不压缩、不遗漏。

**Prompt 策略**（根据 domain_config 动态生成）：
```
你是一个极其严格的信息提取专家。请从以下原始资料中逐条提取每一个事实。

## 提取维度（来自领域分析）：
{domain_config.extraction_dimensions}

## 关键要求：
1. 逐行扫描原始资料，每一个信息点都必须单独列出
2. 不要合并相似信息——每条事实保持独立
3. 不要改写——保持原文的精确表述
4. 不要添加原始资料中没有的任何信息
5. 数值、名称、等级等必须逐字复制

## 原始资料
{raw_content}

请逐条列出所有事实（按维度分组，编号排列）：
```

**输出**：带编号的事实列表（通常 20-60 条/文档）

---

### Pass 2: Wiki 正文生成（Wiki Generation）

**目标**：基于事实列表生成结构化 Wiki 页面，覆盖每一条事实。

**Prompt 策略**（根据 domain_config 动态生成）：
```
你是一位资深百科编辑。请基于以下事实列表，撰写一篇高质量的 Wiki 百科页面。

## 核心原则：无损覆盖
事实列表中的每一条信息都必须出现在 Wiki 页面中，不允许遗漏任何一条。

## 页面结构（来自领域分析）：
{domain_config.wiki_template.sections}

## YAML frontmatter 字段：
{domain_config.frontmatter_fields}

## 写作要求：
1. 使用 Markdown 格式
2. 开头使用 YAML frontmatter 标注元数据
3. 每个章节必须自包含（self-contained）
4. 信息密度要高，不要写空泛的过渡句
5. 绝对不要添加事实列表中没有的信息

## 事实列表
{facts_list}

请输出 Wiki 页面：
```

**输出**：完整的 Markdown Wiki 页面

---

### Pass 3: 双向审查修正（Bidirectional Review）

**目标**：确保 Wiki 页面与原始资料的双向一致性。

**检查 1：遗漏检查（原始资料 → Wiki）**
逐行扫描原始资料，检查每个事实是否在 Wiki 中出现。遗漏的必须补回。

**检查 2：编造检查（Wiki → 原始资料）**
逐段扫描 Wiki，检查每个声明是否有原始资料支撑。编造的必须删除。

**检查 3：准确性检查**
数值、名称、描述是否与原文一致。

**输出**：修正后的完整 Wiki 页面

---

### Pass 4: FAQ 生成（FAQ Generation）

**目标**：为 Wiki 页面生成常见问题及答案，增强可检索性。

**Prompt 策略**：
```
基于以下 Wiki 页面内容，生成 8-10 个用户最可能问的问题及其答案。

要求：
1. 问题要具体，覆盖不同维度
2. 答案要简洁准确，直接引用 Wiki 中的信息
3. 包含各维度的问题（来自 domain_config.extraction_dimensions）
4. 不要添加 Wiki 中没有的信息
```

**输出**：FAQ 章节（附加到 Wiki 页面末尾）

---

### Pass 5: 覆盖率验证（Coverage Verification）

**目标**：逐条验证 Pass 1 提取的每一条事实是否在最终 Wiki 中有对应内容。

**Prompt 策略**：
```
请逐条检查以下事实列表中的每一条信息是否在 Wiki 页面中有对应内容。

对每一条事实，输出：
- ✅ [编号] 已覆盖 — Wiki 中对应内容简述
- ❌ [编号] 未覆盖 — 缺失的内容

最后输出统计：覆盖率：X/Y (百分比)
```

**输出**：覆盖率报告
- 覆盖率 ≥ 95%：通过
- 覆盖率 < 95%：标记为需要人工审查

## 调用工具
```
distill_document(
    raw_content="原始文档内容",
    name="文档名",
    domain_config={...},
    output_dir="/path/to/wiki_output"
)
```

## 输出
- Wiki 页面文件：`{output_dir}/{name}.md`
- 蒸馏报告：`{facts_count, coverage_rate, issues_found, time_elapsed}`

## 性能预期
- 每个文档约 30-90 秒（取决于文档长度和 LLM 速度）
- 5 个 LLM 调用/文档
- 覆盖率目标：≥ 95%