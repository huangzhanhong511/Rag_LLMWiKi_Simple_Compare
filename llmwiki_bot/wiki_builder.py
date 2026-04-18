"""
LLM Wiki 构建模块 (Karpathy 无损蒸馏方案)
用 GPT-5 多轮精炼，将原始数据蒸馏为高质量 Wiki 页面

核心原则：原始数据的每一条信息都必须保留在 Wiki 中（无损）

Pass 1: 逐条事实提取 (Exhaustive Fact Extraction) — 不压缩，不遗漏
Pass 2: Wiki 正文生成 (Wiki Generation) — 必须覆盖所有事实
Pass 3: 双向审查修正 (Bidirectional Review) — 查遗漏 + 查编造
Pass 4: FAQ 生成 (FAQ Generation)
Pass 5: 覆盖率验证 (Coverage Verification)
"""

import os
import glob
import json
import time
import sys
from shared.llm_client import chat_gpt5

DATA_DIR = "data/raw/characters"
WIKI_DIR = "data/wiki"


# ── Pass 1: 逐条事实提取（无损） ─────────────────────────────

EXTRACT_PROMPT = """你是一个极其严格的信息提取专家。请从以下原始资料中**逐条**提取每一个事实，不遗漏任何细节。

## 关键要求：
1. **逐行扫描**原始资料，每一个信息点都必须单独列出
2. **不要合并**相似信息——每条事实保持独立
3. **不要改写**——保持原文的精确表述
4. **不要添加**原始资料中没有的任何信息
5. 数值、名称、等级等必须**逐字复制**

## 输出格式：
用编号列表逐条列出，按原文顺序排列：

[基本信息]
1. （角色名）是...
2. 元素为...
3. ...

[战斗天赋]
4. 普通攻击名为...
5. ...

[命之座]
10. 第一命...
11. ...

[背景故事]
15. ...
16. ...

## 原始资料
{raw_content}

## 请逐条列出所有事实（不要遗漏任何一条）："""


# ── Pass 2: Wiki 正文生成 ─────────────────────────────────

WIKI_GEN_PROMPT = """你是一位资深的游戏百科编辑。请基于以下逐条事实列表，撰写一篇高质量的 Wiki 百科页面。

## 核心原则：无损覆盖
**事实列表中的每一条信息都必须出现在 Wiki 页面中，不允许遗漏任何一条。**
你可以用更好的结构和措辞来组织这些信息，但内容不能减少。

## 写作要求：
1. 使用 Markdown 格式，不要用 ```markdown``` 代码块包裹
2. 开头使用 YAML frontmatter 标注元数据
3. 每个章节必须 **自包含**（self-contained），即单独阅读也能理解
4. 背景故事部分要**完整保留**原始资料中的所有细节，不要缩写
5. 命之座要列出**每一级**的名称和效果
6. 技能描述要包含所有效果点和机制
7. 信息密度要高，不要写空泛的过渡句
8. **绝对不要添加**事实列表中没有的信息

## 页面结构：
- YAML frontmatter（name, element, weapon, rarity, region）
- # 角色名
- ## 基本信息（表格形式，覆盖所有基础属性）
- ## 角色简介（综合描述，不遗漏任何简介信息）
- ## 战斗天赋
  - ### 普通攻击（名称 + 完整描述）
  - ### 元素战技（名称 + 完整描述，包含所有模式/效果）
  - ### 元素爆发（名称 + 完整描述，包含所有效果）
- ## 命之座（每一级的名称和完整效果）
- ## 背景故事（完整保留所有背景信息）

## 逐条事实列表
{facts_list}

## 请输出 Wiki 页面（覆盖以上每一条事实）："""


# ── Pass 3: 双向审查修正 ─────────────────────────────────

REVIEW_PROMPT = """你是一个极其严格的事实核查编辑。请进行**双向检查**：

## 检查 1：遗漏检查（原始资料 → Wiki）
逐行扫描原始资料，检查其中的每一个事实是否都在 Wiki 中出现。
如果有遗漏，你必须把遗漏的信息添加回 Wiki 的相应章节。

## 检查 2：编造检查（Wiki → 原始资料）
逐段扫描 Wiki 页面，检查其中的每一个声明是否都有原始资料的支撑。
如果 Wiki 中有原始资料中**没有**的信息，必须删除。

## 检查 3：准确性检查
- 数值是否精确？
- 名称是否正确？
- 技能效果描述是否与原文一致？

## 输出要求：
1. 先列出你发现的所有问题（格式："[遗漏/编造/错误] 具体问题"）
2. 然后输出**修正后的完整 Wiki 页面**
3. 如果没有问题，说明"未发现问题"，然后原样输出 Wiki 页面
4. 输出纯 Markdown，不要用代码块包裹

## 原始资料
{raw_content}

## 当前 Wiki 页面
{wiki_content}

## 请先列出问题，然后输出修正后的 Wiki 页面："""


# ── Pass 4: FAQ 生成 ─────────────────────────────────────

FAQ_PROMPT = """基于以下 Wiki 页面内容，生成 8-10 个用户最可能问的问题及其答案。

## 要求：
1. 问题要**具体**，覆盖不同方面（基本信息、技能机制、命座效果、背景故事）
2. 答案要**简洁准确**，直接引用 Wiki 中的信息
3. 包含一些**比较性问题**（如"元素战技和元素爆发有什么区别"）
4. 包含至少 1 个关于**背景故事**的问题
5. 包含至少 1 个关于**具体命座效果**的问题
6. 输出格式如下，不要代码块包裹：

## 常见问题

### Q: 问题1？
A: 答案1。

### Q: 问题2？
A: 答案2。

## Wiki 页面内容
{wiki_content}

## 请输出 FAQ 部分："""


# ── Pass 5: 覆盖率验证 ─────────────────────────────────────

VERIFY_PROMPT = """你是一个自动化测试工程师。请逐条检查以下事实列表中的每一条信息是否在 Wiki 页面中有对应内容。

## 输出格式：
对每一条事实，输出：
- ✅ [事实编号] 已覆盖 — Wiki 中对应内容的简述
- ❌ [事实编号] 未覆盖 — 缺失的内容

最后输出统计：
覆盖率：X/Y (百分比)

## 事实列表
{facts_list}

## Wiki 页面
{wiki_content}

## 请逐条验证："""


# ── 构建流程 ─────────────────────────────────────────────

def build_wiki_page_4pass(raw_content: str, name: str, verbose: bool = True) -> str:
    """
    Karpathy 无损蒸馏 Wiki 构建（5-Pass）

    Returns:
        完整的 Wiki 页面内容（Markdown）
    """

    # ── Pass 1: 逐条事实提取 ──
    if verbose:
        print(f"    [Pass 1/5] 逐条事实提取...", end=" ", flush=True)
    t1 = time.time()

    facts_list = chat_gpt5(
        prompt=EXTRACT_PROMPT.format(raw_content=raw_content),
        system="你是一个极其严格的信息提取专家。逐条提取每一个事实，绝不遗漏，绝不添加。",
    )

    if verbose:
        # 统计提取了多少条事实
        fact_count = sum(1 for line in facts_list.split("\n")
                        if line.strip() and line.strip()[0].isdigit())
        print(f"✓ ({time.time()-t1:.1f}s, {fact_count} 条事实)")

    # ── Pass 2: Wiki 生成 ──
    if verbose:
        print(f"    [Pass 2/5] Wiki 正文生成（无损覆盖）...", end=" ", flush=True)
    t2 = time.time()

    wiki_content = chat_gpt5(
        prompt=WIKI_GEN_PROMPT.format(facts_list=facts_list),
        system="你是一位资深游戏百科编辑。你必须在 Wiki 中覆盖事实列表中的每一条信息，不允许遗漏。",
    )

    if verbose:
        print(f"✓ ({time.time()-t2:.1f}s)")

    # ── Pass 3: 双向审查 ──
    if verbose:
        print(f"    [Pass 3/5] 双向审查修正...", end=" ", flush=True)
    t3 = time.time()

    reviewed_content = chat_gpt5(
        prompt=REVIEW_PROMPT.format(raw_content=raw_content, wiki_content=wiki_content),
        system="你是一个极其严格的事实核查编辑。原始资料中的信息不能遗漏，Wiki中不能出现原始资料没有的信息。",
    )

    if verbose:
        print(f"✓ ({time.time()-t3:.1f}s)")

    # 从审查结果中提取修正后的 Wiki（可能包含问题列表 + Wiki）
    # 如果审查输出包含 YAML frontmatter 或 # 标题，从那里开始截取
    wiki_start = -1
    lines = reviewed_content.split("\n")
    for i, line in enumerate(lines):
        if line.strip().startswith("---") and i < len(lines) - 1:
            # 可能是 YAML frontmatter 的开始
            wiki_start = i
            break
        if line.strip().startswith("# ") and not line.strip().startswith("## "):
            wiki_start = i
            break

    if wiki_start > 0:
        # 提取问题列表（审查发现的问题）
        issues_text = "\n".join(lines[:wiki_start]).strip()
        reviewed_wiki = "\n".join(lines[wiki_start:]).strip()
        if verbose and issues_text:
            issue_count = issues_text.count("[遗漏]") + issues_text.count("[编造]") + issues_text.count("[错误]")
            if issue_count > 0:
                print(f"      发现 {issue_count} 个问题并已修正")
    else:
        reviewed_wiki = reviewed_content.strip()

    # ── Pass 4: FAQ 生成 ──
    if verbose:
        print(f"    [Pass 4/5] FAQ 生成...", end=" ", flush=True)
    t4 = time.time()

    faq_section = chat_gpt5(
        prompt=FAQ_PROMPT.format(wiki_content=reviewed_wiki),
        system="你是一个游戏百科问答专家，生成用户最可能问的问题和准确的答案。必须包含背景故事相关问题。",
    )

    if verbose:
        print(f"✓ ({time.time()-t4:.1f}s)")

    # ── 合并最终页面 ──
    final_content = reviewed_wiki.strip()

    # 清理可能的 markdown 代码块包裹
    if final_content.startswith("```markdown"):
        final_content = final_content[len("```markdown"):].strip()
    if final_content.startswith("```"):
        final_content = final_content[3:].strip()
    if final_content.endswith("```"):
        final_content = final_content[:-3].strip()

    # 附加 FAQ
    faq_clean = faq_section.strip()
    if faq_clean.startswith("```"):
        faq_clean = faq_clean.split("\n", 1)[-1]  # 去第一行
    if faq_clean.endswith("```"):
        faq_clean = faq_clean[:-3].strip()

    final_content = final_content + "\n\n" + faq_clean

    # ── Pass 5: 覆盖率验证 ──
    if verbose:
        print(f"    [Pass 5/5] 覆盖率验证...", end=" ", flush=True)
    t5 = time.time()

    verification = chat_gpt5(
        prompt=VERIFY_PROMPT.format(facts_list=facts_list, wiki_content=final_content),
        system="你是一个自动化测试工程师，逐条验证事实覆盖率。",
    )

    if verbose:
        # 提取覆盖率
        coverage_line = ""
        for line in verification.split("\n"):
            if "覆盖率" in line or "coverage" in line.lower():
                coverage_line = line.strip()
                break
        missed = verification.count("❌")
        covered = verification.count("✅")
        total = covered + missed
        if total > 0:
            pct = covered / total * 100
            print(f"✓ ({time.time()-t5:.1f}s, 覆盖 {covered}/{total} = {pct:.0f}%)")
            if missed > 0:
                print(f"      ⚠️ 有 {missed} 条事实未被覆盖")
        else:
            print(f"✓ ({time.time()-t5:.1f}s)")

    total_time = time.time() - t1
    if verbose:
        print(f"    ✅ 总计 {total_time:.1f}s, {len(final_content)} 字符")

    return final_content


def build_all_wiki_pages(data_dir: str = DATA_DIR, wiki_dir: str = WIKI_DIR):
    """为所有角色生成 Wiki 页面（Karpathy 无损蒸馏方案）"""
    print("=" * 60)
    print("📖 构建 LLM Wiki 页面 (Karpathy 无损蒸馏方案)")
    print("   模型: GPT-5 via gen-ai-hub")
    print("   原则: 原始数据 → 无损蒸馏 → Wiki 页面")
    print("=" * 60)

    os.makedirs(wiki_dir, exist_ok=True)
    results = []

    md_files = sorted(glob.glob(os.path.join(data_dir, "*.md")))
    print(f"\n📄 找到 {len(md_files)} 个原始文档\n")

    total_start = time.time()

    for i, filepath in enumerate(md_files, 1):
        filename = os.path.basename(filepath).replace(".md", "")
        print(f"[{i}/{len(md_files)}] 🔄 生成 Wiki: {filename}")

        with open(filepath, "r", encoding="utf-8") as f:
            raw_content = f.read()

        # 5-Pass 构建
        wiki_content = build_wiki_page_4pass(raw_content, filename)

        # 保存
        wiki_path = os.path.join(wiki_dir, f"{filename}.md")
        with open(wiki_path, "w", encoding="utf-8") as f:
            f.write(wiki_content)

        results.append({
            "name": filename,
            "wiki_path": wiki_path,
            "length": len(wiki_content),
        })
        print()

    # 保存清单
    manifest_path = os.path.join(wiki_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    total_time = time.time() - total_start
    print(f"{'=' * 60}")
    print(f"✅ Wiki 构建完成！")
    print(f"   角色数: {len(results)}")
    print(f"   总耗时: {total_time:.1f}s")
    print(f"   保存位置: {wiki_dir}/")
    print(f"{'=' * 60}")

    return results


if __name__ == "__main__":
    build_all_wiki_pages()