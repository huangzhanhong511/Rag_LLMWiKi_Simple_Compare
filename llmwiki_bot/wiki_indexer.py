"""
LLM Wiki 多维索引构建模块

为每个 Wiki 页面构建多维索引，支持精确定位：
- 维度1: 实体名（中英文名、别名）
- 维度2: 技能名（普攻、元素战技、元素爆发）
- 维度3: 专有术语（护盾名、状态名、机制名等）
- 维度4: 命座名（每一级命座的名称）
- 维度5: 身份/称号（神名、职位等）
- 维度6: 结构化属性（元素、武器、地区、稀有度）

查询时通过索引匹配定位到具体 Wiki 文档，返回完整页面内容。
"""

import os
import re
import json
import glob
import yaml

WIKI_DIR = "data/wiki"
INDEX_PATH = "data/wiki_multi_index.json"


def parse_yaml_frontmatter(content: str) -> dict:
    """解析 Wiki 页面的 YAML frontmatter"""
    if not content.startswith("---"):
        return {}
    end = content.find("---", 3)
    if end == -1:
        return {}
    yaml_str = content[3:end].strip()
    try:
        return yaml.safe_load(yaml_str) or {}
    except Exception:
        # 手动解析
        meta = {}
        for line in yaml_str.split("\n"):
            if ":" in line:
                key, val = line.split(":", 1)
                meta[key.strip()] = val.strip()
        return meta


def extract_names(meta: dict, filename: str) -> list[str]:
    """从 frontmatter 提取角色名（中英文、别名）"""
    names = set()
    names.add(filename)
    names.add(filename.lower())
    names.add(filename.replace("_", " "))
    names.add(filename.replace("_", "").lower())

    name_field = meta.get("name", "")
    # 解析 "钟离（Zhongli）" 格式
    if name_field:
        # 提取中文名
        cn_match = re.search(r'([\u4e00-\u9fff]+)', name_field)
        if cn_match:
            names.add(cn_match.group(1))
        # 提取英文名
        en_match = re.search(r'[（(]([A-Za-z_\s]+)[）)]', name_field)
        if en_match:
            en_name = en_match.group(1).strip()
            names.add(en_name)
            names.add(en_name.lower())
            names.add(en_name.replace(" ", "_"))

    return list(names)


def extract_skills(content: str) -> list[str]:
    """从 Wiki 内容中提取技能名"""
    skills = []
    # 匹配 ### 标题中的技能名
    # 格式如: "### 普通攻击·岩雨", "### 元素战技：地心", "### 元素爆发·天星"
    # 或: "### 蝶引来生（元素战技）"
    # 检测常见问题区域，跳过 FAQ
    in_faq = False
    faq_start_patterns = ["常见问题", "FAQ"]
    
    for match in re.finditer(r'###?\s+(.+)', content):
        title = match.group(1).strip()
        # 检测是否进入 FAQ 区域
        if any(p in title for p in faq_start_patterns):
            in_faq = True
            continue
        # 如果遇到非 FAQ 的二级标题，退出 FAQ 区域
        if title.startswith("# ") and not any(p in title for p in faq_start_patterns):
            in_faq = False
        # 跳过 FAQ 区域内的所有 ### 标题
        if in_faq:
            continue
        # 只匹配 ### 标题（三级标题）
        if not match.group(0).strip().startswith("### "):
            continue
        # 提取技能名（去掉类型标注）
        skills.append(title)

        # 分离各部分
        # "普通攻击·岩雨" → "岩雨"
        if "·" in title:
            parts = title.split("·")
            for p in parts:
                p = p.strip()
                if p and p not in ["普通攻击", "Q", "A"]:
                    skills.append(p)

        # "元素战技：地心" → "地心"
        if "：" in title or ":" in title:
            sep = "：" if "：" in title else ":"
            parts = title.split(sep)
            for p in parts[1:]:
                p = p.strip()
                if p:
                    skills.append(p)

        # "蝶引来生（元素战技）" → "蝶引来生"
        paren_match = re.match(r'(.+?)[（(]', title)
        if paren_match:
            skills.append(paren_match.group(1).strip())

    # 去重，过滤 FAQ 中的 Q/A 和无关内容
    filtered = []
    seen = set()
    for s in skills:
        s_clean = s.strip()
        if not s_clean or s_clean in seen:
            continue
        # 过滤 FAQ 问题
        if s_clean.startswith("Q:") or s_clean.startswith("Q："):
            continue
        if s_clean.startswith("A:") or s_clean.startswith("A："):
            continue
        # 过滤过长的（通常是 FAQ 标题）
        if len(s_clean) > 30:
            continue
        # 过滤通用词
        if s_clean in ["元素战技", "元素爆发", "普通攻击"]:
            continue
        seen.add(s_clean)
        filtered.append(s_clean)
    return filtered


def extract_constellations(content: str) -> list[str]:
    """从 Wiki 内容中提取命座名"""
    constellations = []
    in_constellation = False
    for line in content.split("\n"):
        if re.match(r'##\s+命之座', line):
            in_constellation = True
            continue
        if in_constellation:
            if line.startswith("## "):
                break
            # 匹配 "1. 岩之华：..." 或 "1. 岩之华 - ..."
            m = re.match(r'\d+\.\s*(.+?)[：:—\-–]', line)
            if m:
                constellations.append(m.group(1).strip())
            elif re.match(r'\d+\.\s*(.+)', line):
                # 没有冒号的格式
                m2 = re.match(r'\d+\.\s*(.+)', line)
                if m2:
                    name_part = m2.group(1).strip()
                    # 取第一个标点前的部分作为名称
                    name_only = re.split(r'[，。,.]', name_part)[0].strip()
                    if name_only:
                        constellations.append(name_only)
    return constellations


def extract_terms(content: str) -> list[str]:
    """从 Wiki 内容中提取专有术语（「」包裹的术语、引号术语等）"""
    terms = set()
    # 匹配「...」中的术语
    for m in re.finditer(r'「(.+?)」', content):
        term = m.group(1).strip()
        if len(term) >= 2 and len(term) <= 20:
            terms.add(term)
    # 匹配"..."中的术语（中文引号）
    for m in re.finditer(r'\u201c(.+?)\u201d', content):
        term = m.group(1).strip()
        if len(term) >= 2 and len(term) <= 20:
            terms.add(term)
    return list(terms)


def extract_titles(content: str, meta: dict) -> list[str]:
    """从角色简介和背景中提取身份/称号"""
    titles = []
    # 从 "所属" 字段
    # 搜索表格中的所属
    for m in re.finditer(r'\|\s*所属\s*\|\s*(.+?)\s*\|', content):
        titles.append(m.group(1).strip())
    # 搜索身份
    for m in re.finditer(r'\|\s*身份\s*\|\s*(.+?)\s*\|', content):
        titles.append(m.group(1).strip())

    # 从简介/背景中提取 "是XXX" 模式
    intro_section = ""
    for section_name in ["角色简介", "背景故事"]:
        pattern = rf'##\s+{section_name}\s*\n(.*?)(?=\n##|\Z)'
        m = re.search(pattern, content, re.DOTALL)
        if m:
            intro_section += m.group(1) + "\n"

    # 提取 "是...的..." 模式中的称号
    for m in re.finditer(r'是(.{2,20}?)(?:[，。,.])', intro_section):
        title = m.group(1).strip()
        if title and not title.startswith("一"):
            titles.append(title)

    # 提取 "即..." 模式
    for m in re.finditer(r'即(.{2,15}?)(?:[，。,.])', intro_section):
        titles.append(m.group(1).strip())

    # 命之座名
    for m in re.finditer(r'\|\s*命之座\s*\|\s*(.+?)\s*\|', content):
        titles.append(m.group(1).strip())

    # 过滤噪音
    cleaned = set()
    for t in titles:
        t = t.strip()
        if not t or len(t) < 2:
            continue
        # 过滤表格分隔符
        if t.startswith("|") or t.startswith("-"):
            continue
        # 过滤 "命之座" 这种通用词
        if t in ["命之座", "所属", "身份"]:
            continue
        # 过滤过长的描述句
        if len(t) > 25:
            continue
        cleaned.add(t)
    return list(cleaned)


def build_page_index(filename: str, content: str) -> dict:
    """为单个 Wiki 页面构建多维索引"""
    meta = parse_yaml_frontmatter(content)

    index = {
        "filename": filename,
        "names": extract_names(meta, filename),
        "skills": extract_skills(content),
        "constellations": extract_constellations(content),
        "terms": extract_terms(content),
        "titles": extract_titles(content, meta),
        "attributes": {
            "element": meta.get("element", ""),
            "weapon": meta.get("weapon", ""),
            "region": meta.get("region", ""),
            "rarity": meta.get("rarity", ""),
        },
        "wiki_path": os.path.join(WIKI_DIR, f"{filename}.md"),
    }

    return index


def build_all_indexes(wiki_dir: str = WIKI_DIR, save_path: str = INDEX_PATH) -> dict:
    """为所有 Wiki 页面构建索引"""
    print("=" * 60)
    print("📋 构建 Wiki 多维索引")
    print("=" * 60)

    indexes = {}
    md_files = sorted(glob.glob(os.path.join(wiki_dir, "*.md")))

    for filepath in md_files:
        filename = os.path.basename(filepath).replace(".md", "")
        if filename == "manifest":
            continue

        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        index = build_page_index(filename, content)
        indexes[filename] = index

        print(f"\n📄 {filename}:")
        print(f"   名称: {index['names']}")
        print(f"   技能: {index['skills']}")
        print(f"   命座: {index['constellations']}")
        print(f"   术语: {index['terms']}")
        print(f"   称号: {index['titles']}")
        print(f"   属性: {index['attributes']}")

    # 构建倒排索引（加速查询）
    inverted = build_inverted_index(indexes)

    result = {
        "pages": indexes,
        "inverted": inverted,
    }

    # 保存
    with open(save_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n{'=' * 60}")
    print(f"✅ 索引构建完成！")
    print(f"   页面数: {len(indexes)}")
    print(f"   倒排条目: {sum(len(v) for v in inverted.values())}")
    print(f"   保存: {save_path}")
    print(f"{'=' * 60}")

    return result


def build_inverted_index(indexes: dict) -> dict:
    """构建倒排索引：术语/名称 → [页面名]"""
    inverted = {}

    for page_name, idx in indexes.items():
        # 名称 → 页面
        for name in idx["names"]:
            key = name.lower()
            inverted.setdefault(key, [])
            if page_name not in inverted[key]:
                inverted[key].append(page_name)

        # 技能名 → 页面
        for skill in idx["skills"]:
            key = skill.lower()
            inverted.setdefault(key, [])
            if page_name not in inverted[key]:
                inverted[key].append(page_name)

        # 命座名 → 页面
        for const in idx["constellations"]:
            key = const.lower()
            inverted.setdefault(key, [])
            if page_name not in inverted[key]:
                inverted[key].append(page_name)

        # 术语 → 页面
        for term in idx["terms"]:
            key = term.lower()
            inverted.setdefault(key, [])
            if page_name not in inverted[key]:
                inverted[key].append(page_name)

        # 称号 → 页面
        for title in idx["titles"]:
            key = title.lower()
            inverted.setdefault(key, [])
            if page_name not in inverted[key]:
                inverted[key].append(page_name)

        # 属性值 → 页面
        for attr_key, attr_val in idx["attributes"].items():
            if attr_val:
                key = attr_val.lower()
                inverted.setdefault(key, [])
                if page_name not in inverted[key]:
                    inverted[key].append(page_name)

    return inverted


def load_index(index_path: str = INDEX_PATH) -> dict:
    """加载已构建的索引"""
    if not os.path.exists(index_path):
        return build_all_indexes()
    with open(index_path, "r", encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    build_all_indexes()