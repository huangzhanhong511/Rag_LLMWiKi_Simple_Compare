# Step 5: 验证与报告

## 目标
对构建完成的 Wiki 知识库进行全面质量验证，输出构建报告，确保知识库可靠可用。

## 验证维度

### 5.1 完整性验证
- 源文档数 vs Wiki 页面数：是否每个源文档都有对应 Wiki 页面
- 遗漏的文档列表（如果有）

### 5.2 索引质量验证
- 索引文件是否存在且格式正确
- 每个 Wiki 页面是否在索引中有对应条目
- 倒排索引的覆盖情况：
  - 平均每页别名数
  - 平均每页关键词数
  - 孤立页面（没有任何索引指向的页面）

### 5.3 覆盖率汇总
- 汇总所有页面的 Pass 5 覆盖率验证结果
- 总体平均覆盖率
- 低覆盖率页面列表（< 95%）

### 5.4 检索测试（可选）
- 对每个页面的主实体名执行一次检索，验证能否命中
- 随机选取几个别名执行检索，验证别名映射是否生效

## 报告格式

```
═══ LLM Wiki 构建报告 ═══

📋 基本信息
  领域：{domain}
  源文档数：{source_count}
  Wiki 页面数：{wiki_count}
  构建耗时：{elapsed}

📊 覆盖率
  平均覆盖率：{avg_coverage}%
  ≥95% 的页面：{high_count}/{wiki_count}
  <95% 的页面：{low_pages}

🔍 索引统计
  倒排索引条目数：{inverted_count}
  平均别名数/页面：{avg_aliases}
  平均关键词数/页面：{avg_keywords}

⚠️ 需关注
  - {issue_1}
  - {issue_2}

✅ 构建完成
  Wiki 目录：{wiki_dir}
  索引文件：{index_path}
```

## 调用工具
```
verify_wiki(wiki_dir="/path/to/wiki", index_path="/path/to/index.json")
```

## 输出
- 构建报告（打印到控制台 + 保存为 `{output_dir}/build_report.txt`）
- 构建清单 `{output_dir}/manifest.json`：
  ```json
  {
    "domain": "...",
    "built_at": "...",
    "source_count": 6,
    "wiki_count": 6,
    "avg_coverage": 97.5,
    "index_entries": 150,
    "wiki_dir": "...",
    "index_path": "..."
  }