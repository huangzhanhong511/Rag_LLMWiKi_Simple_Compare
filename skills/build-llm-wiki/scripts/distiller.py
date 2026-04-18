"""
通用 5-Pass 无损蒸馏器
将任意领域的知识文档蒸馏为高质量 Wiki 页面
"""

import os
import json
import time
import logging
from typing import Optional

from . import llm_backend

logger = logging.getLogger(__name__)


# ── Step 2: 领域分析 ──────────────────────────────────────


def analyze_domain(documents: list[dict], sample_count: int = 3, domain_hint: str = "") -> dict:
    """
    采样分析文档集合，自动推断领域、Wiki 结构模板、索引维度。

    Args:
        documents: 文档列表 [{name, content, source_type, ...}]
        sample_count: 采样数量
        domain_hint: 可选的领域提示

    Returns:
        domain_config dict
    """
    # 采样：选取中等长度的文档
    sorted_docs = sorted(documents, key=lambda d: d.get("char_count", len(d["content"])))
    n = len(sorted_docs)
    if n <= sample_count:
        samples = sorted_docs
    else:
        # 取中位数附近的
        mid = n // 2
        half = sample_count // 2
        start = max(0, mid - half)
        samples = sorted_docs[start:start + sample_count]

    # 构造采样摘要（每个文档截取前 2000 字符）
    sample_text = ""
    for i, doc in enumerate(samples, 1):
        content_preview = doc["content"][:2000]
        sample_text += f"\n--- 文档 {i}: {doc['name']} (类型: {doc.get('source_type', 'unknown')}) ---\n"
        sample_text += content_preview
        sample_text += "\n"

    hint_section = ""
    if domain_hint:
        hint_section = f"\n## 用户提示\n用户说明这些文档属于：{domain_hint}\n"

    prompt = f"""请分析以下知识文档样本，推断领域特征并输出 JSON 格式的领域配置。
{hint_section}
## 文档样本
{sample_text}

## 请输出以下 JSON 格式的分析结果：
{{
  "domain": "领域描述（一句话）",
  "entity_type": "每个文档描述的实体类型",
  "wiki_template": {{
    "sections": [
      {{"name": "章节名", "description": "简要说明"}}
    ]
  }},
  "extraction_dimensions": ["维度1", "维度2", ...],
  "index_dimensions": {{
    "entity_names": "主实体名 + 别名的说明",
    "keywords": "关键术语的说明",
    "attributes": ["属性字段1", "属性字段2"],
    "relationships": ["关系类型1", "关系类型2"]
  }},
  "frontmatter_fields": ["字段1", "字段2", ...]
}}

请仅输出 JSON，不要输出其他内容。"""

    system = "你是一个知识工程专家，擅长分析文档结构和领域特征。请输出严格的 JSON 格式。"

    response = llm_backend.chat_with_retry(prompt=prompt, system=system)

    # 解析 JSON
    try:
        # 尝试从 markdown code block 中提取
        json_text = response
        if "```json" in json_text:
            json_text = json_text.split("```json")[1].split("```")[0]
        elif "```" in json_text:
            json_text = json_text.split("```")[1].split("```")[0]

        domain_config = json.loads(json_text.strip())
        logger.info(f"领域分析完成: {domain_config.get('domain', 'unknown')}")
        return domain_config

    except (json.JSONDecodeError, IndexError) as e:
        logger.warning(f"领域分析 JSON 解析失败，使用默认配置: {e}")
        return _default_domain_config(domain_hint)


def _default_domain_config(domain_hint: str = "") -> dict:
    """默认领域配置（JSON 解析失败时的 fallback）"""
    return {
        "domain": domain_hint or "通用知识文档",
        "entity_type": "知识条目",
        "wiki_template": {
            "sections": [
                {"name": "概述", "description": "总体介绍"},
                {"name": "详细内容", "description": "核心信息"},
                {"name": "相关信息", "description": "关联内容"},
                {"name": "常见问题", "description": "FAQ"},
            ]
        },
        "extraction_dimensions": ["基本信息", "核心内容", "相关关系", "补充细节"],
        "index_dimensions": {
            "entity_names": "主名称 + 别名",
            "keywords": "重要术语",
            "attributes": ["type", "category"],
            "relationships": ["related_to"],
        },
        "frontmatter_fields": ["name", "type", "category"],
    }


# ── Step 3: 5-Pass 无损蒸馏 ───────────────────────────────


def distill_document(
    raw_content: str,
    name: str,
    domain_config: dict,
    output_dir: str,
) -> dict:
    """
    对单个文档执行 5-Pass 无损蒸馏，生成高质量 Wiki 页面。

    Args:
        raw_content: 原始文档内容
        name: 文档/实体名称
        domain_config: 领域配置
        output_dir: Wiki 输出目录

    Returns:
        {
            "wiki_path": str,
            "facts_count": int,
            "coverage_rate": float,
            "issues": list,
            "time_elapsed": float,
        }
    """
    start_time = time.time()
    issues = []

    logger.info(f"开始蒸馏: {name}")

    # ── Pass 1: 逐条事实提取 ──────────────────────────
    logger.info(f"  Pass 1/5: 事实提取...")
    facts_list = _pass1_extract_facts(raw_content, name, domain_config)
    facts_count = len(facts_list.split("\n"))
    logger.info(f"    提取到约 {facts_count} 行事实")

    # ── Pass 2: Wiki 正文生成 ──────────────────────────
    logger.info(f"  Pass 2/5: Wiki 生成...")
    wiki_draft = _pass2_generate_wiki(facts_list, name, domain_config)

    # ── Pass 3: 双向审查修正 ──────────────────────────
    logger.info(f"  Pass 3/5: 双向审查...")
    wiki_reviewed = _pass3_bidirectional_review(raw_content, wiki_draft, name)

    # ── Pass 4: FAQ 生成 ──────────────────────────────
    logger.info(f"  Pass 4/5: FAQ 生成...")
    faq_section = _pass4_generate_faq(wiki_reviewed, name, domain_config)
    wiki_final = wiki_reviewed.rstrip() + "\n\n" + faq_section

    # ── Pass 5: 覆盖率验证 ──────────────────────────
    logger.info(f"  Pass 5/5: 覆盖率验证...")
    coverage_result = _pass5_verify_coverage(facts_list, wiki_final)

    # 保存 Wiki 页面
    os.makedirs(output_dir, exist_ok=True)
    safe_name = name.replace(" ", "_").replace("/", "_")
    wiki_path = os.path.join(output_dir, f"{safe_name}.md")
    with open(wiki_path, "w", encoding="utf-8") as f:
        f.write(wiki_final)

    elapsed = time.time() - start_time
    logger.info(f"  ✅ 蒸馏完成: {name} (覆盖率: {coverage_result['rate']:.1f}%, 耗时: {elapsed:.1f}s)")

    if coverage_result["rate"] < 95:
        issues.append(f"覆盖率低于 95%: {coverage_result['rate']:.1f}%")

    return {
        "wiki_path": wiki_path,
        "facts_count": facts_count,
        "coverage_rate": coverage_result["rate"],
        "coverage_detail": coverage_result["detail"],
        "issues": issues,
        "time_elapsed": elapsed,
    }


# ── Pass 实现 ─────────────────────────────────────────────


def _pass1_extract_facts(raw_content: str, name: str, domain_config: dict) -> str:
    """Pass 1: 逐条事实提取"""
    dimensions = domain_config.get("extraction_dimensions", ["基本信息", "核心内容"])
    dimensions_text = "\n".join(f"- {d}" for d in dimensions)

    prompt = f"""你是一个极其严格的信息提取专家。请从以下关于「{name}」的原始资料中逐条提取每一个事实。

## 提取维度：
{dimensions_text}

## 关键要求：
1. 逐行扫描原始资料，每一个信息点都必须单独列出
2. 不要合并相似信息——每条事实保持独立
3. 不要改写——保持原文的精确表述
4. 不要添加原始资料中没有的任何信息
5. 数值、名称、等级等必须逐字复制
6. 使用编号列表，按维度分组

## 原始资料
{raw_content}

请逐条列出所有事实（按维度分组，编号排列）："""

    system = "你是一个严格的信息提取专家。只提取原文中明确存在的信息，绝不添加、推断或改写。"
    return llm_backend.chat_with_retry(prompt=prompt, system=system)


def _pass2_generate_wiki(facts_list: str, name: str, domain_config: dict) -> str:
    """Pass 2: Wiki 正文生成"""
    sections = domain_config.get("wiki_template", {}).get("sections", [])
    sections_text = "\n".join(
        f"- **{s['name']}**: {s.get('description', '')}" for s in sections
    )

    frontmatter_fields = domain_config.get("frontmatter_fields", ["name", "type"])
    frontmatter_text = ", ".join(frontmatter_fields)

    prompt = f"""你是一位资深百科编辑。请基于以下关于「{name}」的事实列表，撰写一篇高质量的 Wiki 百科页面。

## 核心原则：无损覆盖
事实列表中的每一条信息都必须出现在 Wiki 页面中，不允许遗漏任何一条。

## 页面结构：
{sections_text}

## YAML frontmatter 字段：{frontmatter_text}

## 写作要求：
1. 使用 Markdown 格式
2. 开头使用 YAML frontmatter（--- 包裹）标注元数据
3. 每个章节必须自包含（self-contained），便于独立检索
4. 信息密度要高，不要写空泛的过渡句
5. 「」标注重要术语和专有名词
6. 绝对不要添加事实列表中没有的信息

## 事实列表
{facts_list}

请输出完整的 Wiki 页面："""

    system = "你是一位严谨的百科编辑。基于事实列表撰写 Wiki 页面，确保无损覆盖每一条信息。"
    return llm_backend.chat_with_retry(prompt=prompt, system=system)


def _pass3_bidirectional_review(raw_content: str, wiki_draft: str, name: str) -> str:
    """Pass 3: 双向审查修正"""
    prompt = f"""你是一位严格的百科审校员。请对以下关于「{name}」的 Wiki 草稿进行双向审查。

## 审查任务：

### 检查 1：遗漏检查（原始资料 → Wiki）
逐行扫描原始资料，检查每个信息点是否在 Wiki 中出现。遗漏的信息必须补回。

### 检查 2：编造检查（Wiki → 原始资料）
逐段扫描 Wiki，检查每个声明是否有原始资料支撑。编造的内容必须删除。

### 检查 3：准确性检查
数值、名称、描述是否与原文完全一致。

## 原始资料
{raw_content}

## Wiki 草稿
{wiki_draft}

请输出修正后的完整 Wiki 页面（不要输出审查过程，只输出最终结果）："""

    system = "你是一位严格的百科审校员。确保 Wiki 与原始资料双向一致：不遗漏、不编造、不失真。"
    return llm_backend.chat_with_retry(prompt=prompt, system=system)


def _pass4_generate_faq(wiki_content: str, name: str, domain_config: dict) -> str:
    """Pass 4: FAQ 生成"""
    dimensions = domain_config.get("extraction_dimensions", ["基本信息"])
    dimensions_text = ", ".join(dimensions)

    prompt = f"""基于以下关于「{name}」的 Wiki 页面内容，生成 8-10 个用户最可能问的问题及答案。

## 要求：
1. 问题要具体，不要太笼统
2. 覆盖不同维度：{dimensions_text}
3. 答案要简洁准确，直接引用 Wiki 中的信息
4. 不要添加 Wiki 中没有的信息
5. 用 Markdown 格式，每个问答用 ### Q: / **A:** 格式

## Wiki 页面内容
{wiki_content}

请输出 FAQ 章节（以 ## 常见问题 开头）："""

    system = "你是一位百科 FAQ 编写专家。只基于给定内容生成问答，不添加额外信息。"
    return llm_backend.chat_with_retry(prompt=prompt, system=system)


def _pass5_verify_coverage(facts_list: str, wiki_final: str) -> dict:
    """Pass 5: 覆盖率验证"""
    prompt = f"""请逐条检查以下事实列表中的每一条信息是否在 Wiki 页面中有对应内容。

对每一条事实，输出：
- ✅ [编号] 已覆盖
- ❌ [编号] 未覆盖 — 缺失的内容

最后一行输出：覆盖率：X/Y

## 事实列表
{facts_list}

## Wiki 页面
{wiki_final}

请逐条检查："""

    system = "你是一位严格的质量审核员。逐条检查事实覆盖情况，不放过任何遗漏。"
    result = llm_backend.chat_with_retry(prompt=prompt, system=system)

    # 解析覆盖率
    rate = _parse_coverage_rate(result)

    return {"rate": rate, "detail": result}


def _parse_coverage_rate(verification_text: str) -> float:
    """从验证文本中解析覆盖率"""
    import re

    # 尝试匹配 "覆盖率：X/Y" 或 "X/Y" 格式
    patterns = [
        r"覆盖率[：:]\s*(\d+)\s*/\s*(\d+)",
        r"(\d+)\s*/\s*(\d+)\s*[=(（]?\s*[\d.]+%",
        r"(\d+)\s*/\s*(\d+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, verification_text)
        if match:
            covered = int(match.group(1))
            total = int(match.group(2))
            if total > 0:
                return (covered / total) * 100

    # 退而求其次：数 ✅ 和 ❌
    covered = verification_text.count("✅")
    missed = verification_text.count("❌")
    total = covered + missed
    if total > 0:
        return (covered / total) * 100

    # 无法解析，返回默认值
    logger.warning("无法解析覆盖率，返回默认 90%")
    return 90.0