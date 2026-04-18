# Step 1: 扫描知识源

## 目标
扫描用户指定的目录路径，自动发现和加载各种格式的知识文档，输出统一格式的文档列表。

## 支持的文档格式

| 格式 | 识别方式 | 加载方法 |
|------|---------|---------|
| Markdown (.md) | 文件扩展名 | 直接读取文本 |
| 纯文本 (.txt) | 文件扩展名 | 直接读取文本 |
| PDF (.pdf) | 文件扩展名 | 用 pdfplumber 提取文本 |
| URL 列表 (.urls) | 文件扩展名 | 逐行读取 URL，抓取网页正文 |
| 网页链接 (http/https) | URL 格式 | requests + BeautifulSoup 提取正文 |
| GitHub 链接 | github.com 域名 | GitHub API / raw 内容获取 |
| Wiki 链接 | wikipedia/fandom 域名 | 抓取 Wiki 页面正文 |

## 执行步骤

### 1.1 扫描目录
- 递归遍历 `source_dir` 下的所有文件
- 按扩展名分类：`.md`, `.txt`, `.pdf`, `.urls`
- 如果发现 `.urls` 文件，解析其中的链接

### 1.2 加载文档
对每个发现的文件/链接：
- **本地文件**：直接读取内容
- **PDF**：提取所有页面的文本
- **URL**：抓取网页，提取 `<article>` 或 `<main>` 或 `<body>` 中的正文
- **GitHub**：
  - 如果是文件链接：获取 raw 内容
  - 如果是仓库链接：获取 README.md
- **Wiki**：提取词条正文

### 1.3 输出格式
每个文档统一为：
```json
{
  "name": "文档名（去掉扩展名）",
  "content": "文档全文内容",
  "source_type": "md | txt | pdf | url | github | wiki",
  "source_path": "原始路径或 URL",
  "char_count": 12345
}
```

## 调用工具
```
load_sources(source_dir="/path/to/docs", file_patterns=["*.md", "*.txt", "*.pdf"], recursive=true)
```

## 输出
- 文档列表 `documents: list[dict]`
- 扫描统计：发现文件数、成功加载数、各格式分布

## 异常处理
- 文件编码错误：尝试 UTF-8 → GBK → Latin-1
- PDF 解析失败：记录警告，跳过该文件
- URL 请求失败：重试 2 次，仍失败则跳过
- 空文件：跳过，记录警告