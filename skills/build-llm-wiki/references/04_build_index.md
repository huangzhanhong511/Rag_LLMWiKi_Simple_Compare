# Step 4: 自动构建索引

## 目标
用 LLM 从每个 Wiki 页面自动提取索引条目，构建多维倒排索引，
使知识库支持精确检索。**所有索引（包括别名）完全由 LLM 自动生成，无需手动维护。**

## 索引架构

### 4.1 页面索引（Per-Page Index）
对每个 Wiki 页面，用 LLM structured output 提取：

```json
{
  "page_name": "Zhongli",
  "entity_name": "钟离",
  "aliases": ["钟离", "Zhongli", "岩王爷", "岩神", "摩拉克斯", "Morax"],
  "keywords": ["地心", "天星", "玉璋护盾", "金石共命", "岩脊"],
  "sub_entities": {
    "skills": ["地心", "天星", "岩雨"],
    "constellations": ["岩之华", "石之柱", "玉之璋", "黄金之雨", "天之权", "金石共命"],
    "terms": ["玉璋护盾", "岩脊", "共鸣伤害"]
  },
  "attributes": {
    "element": "岩",
    "weapon": "长柄武器",
    "rarity": "★★★★★",
    "region": "璃月"
  },
  "relationships": ["往生堂客卿", "璃月七星", "岩之魔神"]
}
```

### 4.2 LLM 提取 Prompt

```
你是一个知识库索引专家。请从以下 Wiki 页面中提取索引条目。

## 要求：
1. **entity_name**：主实体的最常用名称
2. **aliases**：所有可能的称呼方式，包括：
   - 中文名、英文名
   - 缩写、简称、昵称
   - 头衔、称号
   - 用户可能使用的任何搜索词
3. **keywords**：页面中的重要专有名词（技能名、术语、机制名等）
4. **sub_entities**：按类型分组的子实体
5. **attributes**：从 YAML frontmatter 或正文中提取的结构化属性
6. **relationships**：实体与其他实体/组织/类别的关系

## 索引维度参考（来自领域分析）：
{domain_config.index_dimensions}

## Wiki 页面内容
{wiki_content}

请输出 JSON 格式的索引条目：
```

### 4.3 倒排索引构建
将所有页面索引合并为倒排索引：

```
术语/别名 → [页面名列表]
```

构建规则：
- **aliases** 中每一项 → 映射到该页面
- **keywords** 中每一项 → 映射到该页面
- **sub_entities** 中每一项 → 映射到该页面
- **attributes** 的每个值 → 映射到该页面
- **relationships** 中每一项 → 映射到该页面
- 所有 key 统一 lowercase 后存储

### 4.4 索引文件格式

```json
{
  "pages": {
    "Zhongli": { "entity_name": "钟离", "aliases": [...], ... },
    "Hu_Tao": { "entity_name": "胡桃", "aliases": [...], ... }
  },
  "inverted": {
    "钟离": ["Zhongli"],
    "岩王爷": ["Zhongli"],
    "地心": ["Zhongli"],
    "长柄武器": ["Zhongli", "Hu_Tao", "Raiden_Shogun"],
    ...
  },
  "metadata": {
    "built_at": "2024-01-01T00:00:00",
    "page_count": 6,
    "inverted_entries": 150,
    "domain": "游戏角色百科"
  }
}
```

## 调用工具

```
# 对每个页面提取索引
page_index = build_page_index(wiki_content="...", page_name="Zhongli")

# 合并为倒排索引
build_inverted_index(page_indexes=[...], output_path="/path/to/index.json")
```

## 输出
- 索引文件：`{output_dir}/wiki_index.json`
- 索引统计：页面数、倒排条目数、平均别名数/页面

## 自动别名生成的关键
LLM 被要求生成"用户可能使用的任何搜索词"，这意味着：
- 不仅提取文档中显式出现的名称
- 还推断常见叫法（如"岩王爷"可能不在原文中，但 LLM 知道这是钟离的别称）
- 这是 LLM 驱动索引相比规则索引的核心优势