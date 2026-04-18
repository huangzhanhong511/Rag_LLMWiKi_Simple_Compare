"""
LLM 驱动的自动索引构建器
从 Wiki 页面自动提取索引条目，构建多维倒排索引
"""

import os
import json
import time
import logging
from pathlib import Path
from datetime import datetime

from . import llm_backend

logger = logging.getLogger(__name__)


def build_page_index(wiki_content: str, page_name: str, domain_config: dict = None) -> dict:
    """
    用 LLM 从单个 Wiki 页面提取索引条目。

    Args:
        wiki_content: Wiki 页面 Markdown 内容
        page_name: 页面名称
        domain_config: 领域配置（可选，用于提供索引维度参考）

    Returns:
        页面索引 dict
    """
    index_hint = ""
    if domain_config and "index_dimensions" in domain_config:
        dims = domain_config["index_dimensions"]
        index_hint = f"""
## 索引维度参考（来自领域分析）：
- entity_names: {dims.get('entity_names', '主名称+别名')}
- keywords: {dims.get('keywords', '重要术语')}
- attributes: {json.dumps(dims.get('attributes', []), ensure_ascii=False)}
- relationships: {json.dumps(dims.get('relationships', []), ensure_ascii=False)}
"""

    prompt = f"""你是一个知识库索引专家。请从以下 Wiki 页面中提取索引条目。

## 要求：
1. **entity_name**：主实体的最常用名称
2. **aliases**：所有可能的称呼方式（中文名、英文名、缩写、昵称、头衔等，以及用户可能使用的任何搜索词）
3. **keywords**：页面中的重要专有名词（技能名、术语、机制名等）
4. **sub_entities**：按类型分组的子实体
5. **attributes**：从 YAML frontmatter 或正文中提取的结构化属性
6. **relationships**：实体与其他实体/组织/类别的关系
{index_hint}
## Wiki 页面内容
{wiki_content}

请输出严格的 JSON 格式（不要用 markdown code block 包裹）：
{{
  "page_name": "{page_name}",
  "entity_name": "...",
  "aliases": ["...", "..."],
  "keywords": ["...", "..."],
  "sub_entities": {{"类型1": ["...", "..."], "类型2": ["..."]}},
  "attributes": {{"字段1": "值1", "字段2": "值2"}},
  "relationships": ["...", "..."]
}}"""

    system = "你是知识库索引专家。输出严格的 JSON 格式，不要添加任何其他文字。"
    response = llm_backend.chat_with_retry(prompt=prompt, system=system)

    try:
        json_text = response.strip()
        if "```json" in json_text:
            json_text = json_text.split("```json")[1].split("```")[0]
        elif "```" in json_text:
            json_text = json_text.split("```")[1].split("```")[0]
        page_index = json.loads(json_text.strip())
        page_index["page_name"] = page_name
        return page_index
    except (json.JSONDecodeError, IndexError) as e:
        logger.warning(f"索引提取 JSON 解析失败 ({page_name}): {e}")
        return {
            "page_name": page_name,
            "entity_name": page_name,
            "aliases": [page_name],
            "keywords": [],
            "sub_entities": {},
            "attributes": {},
            "relationships": [],
        }


def build_inverted_index(page_indexes: list[dict], output_path: str, domain: str = "") -> dict:
    """
    合并所有页面索引，构建倒排索引。

    Args:
        page_indexes: 页面索引列表
        output_path: 输出文件路径
        domain: 领域描述

    Returns:
        完整索引 dict
    """
    pages = {}
    inverted = {}

    for pidx in page_indexes:
        pname = pidx["page_name"]
        pages[pname] = pidx

        # 添加倒排条目
        all_terms = []

        # aliases
        for alias in pidx.get("aliases", []):
            all_terms.append(alias)

        # keywords
        for kw in pidx.get("keywords", []):
            all_terms.append(kw)

        # sub_entities (展开所有值)
        for category, items in pidx.get("sub_entities", {}).items():
            if isinstance(items, list):
                all_terms.extend(items)
            elif isinstance(items, str):
                all_terms.append(items)

        # attributes (值)
        for key, val in pidx.get("attributes", {}).items():
            if isinstance(val, str):
                all_terms.append(val)
            elif isinstance(val, list):
                all_terms.extend(val)

        # relationships
        for rel in pidx.get("relationships", []):
            all_terms.append(rel)

        # entity_name
        all_terms.append(pidx.get("entity_name", pname))

        # 写入倒排索引
        for term in all_terms:
            if not term or not isinstance(term, str):
                continue
            key = term.strip().lower()
            if key not in inverted:
                inverted[key] = []
            if pname not in inverted[key]:
                inverted[key].append(pname)

    # 构建完整索引
    full_index = {
        "pages": pages,
        "inverted": inverted,
        "metadata": {
            "built_at": datetime.now().isoformat(),
            "page_count": len(pages),
            "inverted_entries": len(inverted),
            "domain": domain,
        },
    }

    # 保存
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(full_index, f, ensure_ascii=False, indent=2)

    logger.info(f"索引构建完成: {len(pages)} 页面, {len(inverted)} 倒排条目 → {output_path}")
    return full_index


def build_wiki_index(wiki_dir: str, output_path: str = None, domain_config: dict = None) -> dict:
    """
    一键索引：扫描 wiki_dir 下的所有 .md 文件，构建完整索引。

    Args:
        wiki_dir: Wiki 页面目录
        output_path: 索引输出路径（默认 wiki_dir/wiki_index.json）
        domain_config: 领域配置

    Returns:
        完整索引 dict
    """
    if output_path is None:
        output_path = os.path.join(wiki_dir, "wiki_index.json")

    # 扫描 Wiki 文件
    wiki_files = sorted(Path(wiki_dir).glob("*.md"))
    if not wiki_files:
        raise FileNotFoundError(f"未找到 Wiki 文件: {wiki_dir}")

    logger.info(f"开始索引构建: {len(wiki_files)} 个 Wiki 页面")

    page_indexes = []
    for wf in wiki_files:
        content = wf.read_text(encoding="utf-8")
        pname = wf.stem
        logger.info(f"  索引提取: {pname}")
        pidx = build_page_index(content, pname, domain_config)
        page_indexes.append(pidx)

    domain = ""
    if domain_config:
        domain = domain_config.get("domain", "")

    return build_inverted_index(page_indexes, output_path, domain)