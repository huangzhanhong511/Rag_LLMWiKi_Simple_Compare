# 检索算法详解

## 4 层匹配检索架构

Wiki 知识库的检索采用 4 层渐进式匹配策略，从精确到模糊依次尝试，确保高召回率的同时优先返回最精确的结果。

## Layer 1: 精确匹配（Exact Match）

查询字符串（经 lowercase 处理后）直接在倒排索引中查找。

```
query = "钟离"
→ inverted_index["钟离"] → ["Zhongli"]
```

**特点**：零误差，最快速。

## Layer 2: 别名匹配（Alias Match）

遍历所有页面的 aliases 列表，检查查询是否匹配某个别名。

```
query = "岩王爷"
→ pages["Zhongli"].aliases 包含 "岩王爷"
→ 命中 Zhongli 页面
```

**特点**：利用 LLM 自动生成的别名，覆盖用户各种叫法。

## Layer 3: 模糊匹配（Fuzzy Match）

当前两层未命中时，使用以下策略：
- **子串包含**：查询是否是某个索引 key 的子串，或反之
- **编辑距离**：计算查询与索引 key 的 Levenshtein 距离，阈值内视为匹配
- **拼音匹配**（中文场景）：将查询和索引 key 转换为拼音后比较

```
query = "钟离的技能"
→ 子串 "钟离" 匹配倒排索引
→ 命中 Zhongli 页面
```

**特点**：容错性强，适合用户输入不精确的场景。

## Layer 4: 语义匹配（Semantic Match）

从查询中提取关键词，分别在倒排索引中查找，合并结果。

```
query = "璃月的岩元素长柄武器角色"
→ 关键词: ["璃月", "岩", "长柄武器"]
→ "璃月" → [Zhongli, Hu_Tao, ...]
→ "岩" → [Zhongli, Albedo, ...]
→ "长柄武器" → [Zhongli, Hu_Tao, Raiden_Shogun, ...]
→ 交集/加权排序 → Zhongli (命中3个关键词)
```

**特点**：支持多条件组合查询，利用属性索引实现结构化检索。

## 结果排序

检索结果按以下优先级排序：
1. 精确匹配 > 别名匹配 > 模糊匹配 > 语义匹配
2. 同层内按命中关键词数量排序
3. 返回匹配页面列表及对应的匹配层级和置信度

## 输出格式

```json
{
  "query": "钟离",
  "results": [
    {
      "page_name": "Zhongli",
      "entity_name": "钟离",
      "match_type": "exact",
      "confidence": 1.0,
      "matched_keys": ["钟离"]
    }
  ],
  "total": 1
}