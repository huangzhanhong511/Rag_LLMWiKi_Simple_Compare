# Step 2: 领域分析

## 目标
从已加载的文档集合中采样分析，自动推断知识领域特征，生成领域配置（domain_config），
指导后续蒸馏和索引步骤的 prompt 和结构。

## 为什么需要领域分析？
不同领域的知识文档结构差异巨大：
- **游戏角色百科**：有技能、命座、属性等固定维度
- **API 文档**：有接口名、参数、返回值、错误码等
- **产品手册**：有功能、规格、使用步骤等
- **学术论文**：有摘要、方法、实验、结论等

领域分析让蒸馏器和索引器能**自适应**任何领域。

## 执行步骤

### 2.1 采样选取
- 从文档列表中随机选取 `sample_count`（默认 3）个文档
- 优先选取内容最丰富的（按 char_count 排序取中位数附近的）

### 2.2 LLM 领域推断
将采样文档发送给 LLM，要求分析并输出：

```
请分析以下知识文档样本，推断：

1. **领域描述**：这些文档属于什么知识领域？（一句话）
2. **文档类型**：每个文档描述的是什么类型的实体？（如"游戏角色"、"API接口"、"产品功能"）
3. **Wiki 结构模板**：推荐的 Wiki 页面应包含哪些章节？列出章节名和简要说明。
4. **事实提取维度**：从这类文档中应提取哪些维度的信息？（如"基本属性"、"技能描述"、"背景故事"）
5. **索引维度**：检索时应从 Wiki 页面中提取哪些类型的索引条目？
   - 实体名和别名
   - 关键术语
   - 结构化属性（哪些字段？）
   - 关系（属于什么类别/组织）
6. **YAML frontmatter 字段**：Wiki 页面的元数据应包含哪些字段？
```

### 2.3 输出：domain_config
```json
{
  "domain": "游戏角色百科",
  "entity_type": "游戏角色",
  "wiki_template": {
    "sections": [
      {"name": "基本信息", "description": "表格形式展示基础属性"},
      {"name": "角色简介", "description": "综合描述"},
      {"name": "战斗天赋", "description": "技能详细描述"},
      {"name": "命之座", "description": "每级命座效果"},
      {"name": "背景故事", "description": "完整背景信息"}
    ]
  },
  "extraction_dimensions": [
    "基本属性（元素、武器、稀有度等）",
    "技能名称和效果",
    "命座名称和效果",
    "背景故事细节"
  ],
  "index_dimensions": {
    "entity_names": "主实体名 + 中英文名 + 别名",
    "keywords": "技能名、命座名、专有术语",
    "attributes": ["element", "weapon", "rarity", "region"],
    "relationships": ["所属组织", "关联角色"]
  },
  "frontmatter_fields": ["name", "element", "weapon", "rarity", "region"]
}
```

## 调用工具
```
analyze_domain(documents=[...], sample_count=3)
```

## 输出
- `domain_config: dict` — 领域配置，传递给后续步骤

## 注意事项
- 如果用户提供了 `domain_hint`，将其作为额外上下文注入 LLM 分析 prompt
- domain_config 会缓存，相同领域的多次构建不需要重复分析
- 分析结果应人类可读，方便用户验证和微调