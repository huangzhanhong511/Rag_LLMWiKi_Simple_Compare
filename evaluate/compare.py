"""
RAG vs RAG Small-to-Big vs LLM Wiki 三方对比评估
自动化测试三种方案的回答质量、速度、准确度
"""

import json
import time
import os
from shared.llm_client import chat as llm_chat, chat_gpt5
from rag_bot.chat import ask as rag_ask, ask_s2b as rag_s2b_ask
from llmwiki_bot.chat import ask as wiki_ask

RESULTS_DIR = "evaluate/results"

# 测试问题集：覆盖不同角色和问题类型（~25题）
TEST_QUESTIONS = [
    # ── 基本信息 ──
    {"q": "胡桃的元素是什么？", "expected_source": "Hu_Tao", "type": "基本信息"},
    {"q": "钟离使用什么武器？", "expected_source": "Zhongli", "type": "基本信息"},
    {"q": "芙宁娜的稀有度是多少？", "expected_source": "Furina", "type": "基本信息"},
    {"q": "甘雨使用什么武器？", "expected_source": "Ganyu", "type": "基本信息"},
    {"q": "纳西妲是什么元素的角色？", "expected_source": "Nahida", "type": "基本信息"},

    # ── 技能相关 ──
    {"q": "胡桃的元素爆发叫什么？有什么效果？", "expected_source": "Hu_Tao", "type": "技能"},
    {"q": "雷电将军的元素战技是什么？", "expected_source": "Raiden_Shogun", "type": "技能"},
    {"q": "甘雨的元素战技有什么效果？", "expected_source": "Ganyu", "type": "技能"},
    {"q": "纳西妲的元素爆发能做什么？", "expected_source": "Nahida", "type": "技能"},
    {"q": "钟离的元素战技点按和长按有什么区别？", "expected_source": "Zhongli", "type": "技能"},
    {"q": "芙宁娜的元素战技孤心沙龙有哪些模式？", "expected_source": "Furina", "type": "技能"},

    # ── 命之座 ──
    {"q": "钟离的六命效果是什么？", "expected_source": "Zhongli", "type": "命座"},
    {"q": "芙宁娜的一命有什么效果？", "expected_source": "Furina", "type": "命座"},
    {"q": "胡桃的六命「蝶归之来」效果是什么？", "expected_source": "Hu_Tao", "type": "命座"},
    {"q": "雷电将军的二命效果是什么？", "expected_source": "Raiden_Shogun", "type": "命座"},

    # ── 背景故事 ──
    {"q": "胡桃的背景故事是什么？", "expected_source": "Hu_Tao", "type": "背景"},
    {"q": "纳西妲在游戏中是什么身份？", "expected_source": "Nahida", "type": "背景"},
    {"q": "雷电将军为什么执着于永恒？", "expected_source": "Raiden_Shogun", "type": "背景"},
    {"q": "甘雨是什么血统？", "expected_source": "Ganyu", "type": "背景"},

    # ── 综合/术语 ──
    {"q": "钟离的护盾有什么特点？", "expected_source": "Zhongli", "type": "综合"},
    {"q": "玉璋护盾的护盾强度基于什么？", "expected_source": "Zhongli", "type": "综合"},
    {"q": "蝶引来生是什么技能？", "expected_source": "Hu_Tao", "type": "综合"},
    {"q": "所闻遍计点按与长按有什么区别？", "expected_source": "Nahida", "type": "综合"},

    # ── 属性/跨角色查询 ──
    {"q": "哪些角色使用长柄武器？", "expected_source": "Zhongli", "type": "属性查询"},
    {"q": "谁是草之神？", "expected_source": "Nahida", "type": "属性查询"},
]

EVAL_PROMPT = """请你作为评估者，对以下 AI 回答进行评分。

## 用户问题
{question}

## AI 回答
{answer}

## 评分标准（1-5分）
- 5分: 准确、完整、简洁，完全回答了问题
- 4分: 基本准确完整，有小瑕疵
- 3分: 部分正确但不够完整或有轻微错误
- 2分: 大部分不准确或严重不完整
- 1分: 完全错误或未回答问题

请只输出一个数字（1-5），不要其他内容。"""


def evaluate_answer(question: str, answer: str) -> int:
    """用 GPT-5 对回答评分"""
    prompt = EVAL_PROMPT.format(question=question, answer=answer)
    try:
        score_str = chat_gpt5(
            prompt=prompt,
            system="你是一个严格的评估者，只输出1到5的数字，不要输出任何其他内容。",
        )
        score = int(score_str.strip().split()[0])
        return max(1, min(5, score))
    except (ValueError, IndexError):
        return 3  # 默认分数


def check_source_hit(expected: str, sources: list[str]) -> bool:
    """检查是否命中了正确的来源"""
    return expected in sources


def run_comparison():
    """运行三方对比：RAG 基础版 vs RAG Small-to-Big vs LLM Wiki"""
    print("=" * 70)
    print("⚖️  RAG vs RAG Small-to-Big vs LLM Wiki 三方对比评估")
    print("=" * 70)
    print(f"测试问题数: {len(TEST_QUESTIONS)}\n")

    os.makedirs(RESULTS_DIR, exist_ok=True)
    results = []

    for i, test in enumerate(TEST_QUESTIONS, 1):
        q = test["q"]
        expected = test["expected_source"]
        qtype = test["type"]

        print(f"[{i}/{len(TEST_QUESTIONS)}] {q}")

        # ── RAG 基础版 ──
        print("  🔵 RAG...", end=" ", flush=True)
        rag_result = rag_ask(q, top_k=5, verbose=False)
        rag_score = evaluate_answer(q, rag_result["answer"])
        rag_hit = check_source_hit(expected, rag_result["sources"])
        print(f"✅ {rag_result['time']:.1f}s, 评分={rag_score}, 命中={rag_hit}")

        # ── RAG Small-to-Big ──
        print("  🟡 S2B...", end=" ", flush=True)
        s2b_result = rag_s2b_ask(q, top_k=5, verbose=False)
        s2b_score = evaluate_answer(q, s2b_result["answer"])
        s2b_hit = check_source_hit(expected, s2b_result["sources"])
        print(f"✅ {s2b_result['time']:.1f}s, 评分={s2b_score}, 命中={s2b_hit}")

        # ── LLM Wiki ──
        print("  🟢 Wiki...", end=" ", flush=True)
        wiki_result = wiki_ask(q, verbose=False)
        wiki_score = evaluate_answer(q, wiki_result["answer"])
        wiki_hit = check_source_hit(expected, wiki_result["sources"])
        print(f"✅ {wiki_result['time']:.1f}s, 评分={wiki_score}, 命中={wiki_hit}")

        results.append({
            "question": q,
            "type": qtype,
            "expected_source": expected,
            "rag": {
                "answer": rag_result["answer"],
                "sources": rag_result["sources"],
                "time": round(rag_result["time"], 2),
                "score": rag_score,
                "source_hit": rag_hit,
            },
            "s2b": {
                "answer": s2b_result["answer"],
                "sources": s2b_result["sources"],
                "time": round(s2b_result["time"], 2),
                "score": s2b_score,
                "source_hit": s2b_hit,
            },
            "wiki": {
                "answer": wiki_result["answer"],
                "sources": wiki_result["sources"],
                "time": round(wiki_result["time"], 2),
                "score": wiki_score,
                "source_hit": wiki_hit,
            },
        })
        print()

    # 保存详细结果
    detail_path = os.path.join(RESULTS_DIR, "comparison_detail.json")
    with open(detail_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # 生成报告
    report = generate_report(results)
    report_path = os.path.join(RESULTS_DIR, "comparison_report.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(report)
    print(f"\n📄 详细结果: {detail_path}")
    print(f"📊 对比报告: {report_path}")

    return results


def generate_report(results: list[dict]) -> str:
    """生成 Markdown 三方对比报告"""
    n = len(results)

    # 汇总统计
    rag_scores = [r["rag"]["score"] for r in results]
    s2b_scores = [r["s2b"]["score"] for r in results]
    wiki_scores = [r["wiki"]["score"] for r in results]

    rag_times = [r["rag"]["time"] for r in results]
    s2b_times = [r["s2b"]["time"] for r in results]
    wiki_times = [r["wiki"]["time"] for r in results]

    rag_hits = sum(1 for r in results if r["rag"]["source_hit"])
    s2b_hits = sum(1 for r in results if r["s2b"]["source_hit"])
    wiki_hits = sum(1 for r in results if r["wiki"]["source_hit"])

    avg_rag = sum(rag_scores) / n
    avg_s2b = sum(s2b_scores) / n
    avg_wiki = sum(wiki_scores) / n

    avg_rag_t = sum(rag_times) / n
    avg_s2b_t = sum(s2b_times) / n
    avg_wiki_t = sum(wiki_times) / n

    # 找优胜者
    def best_of_3(a, b, c, names=("RAG", "S2B", "Wiki"), higher_better=True):
        vals = [(a, names[0]), (b, names[1]), (c, names[2])]
        if higher_better:
            vals.sort(key=lambda x: x[0], reverse=True)
        else:
            vals.sort(key=lambda x: x[0])
        if vals[0][0] == vals[1][0]:
            return "持平"
        return vals[0][1]

    report = f"""# RAG vs RAG Small-to-Big vs LLM Wiki 三方对比评估报告

## 总体对比

| 指标 | RAG 基础版 | RAG Small-to-Big | LLM Wiki v3 | 优胜 |
|------|-----------|-----------------|-------------|------|
| 平均评分 (1-5) | {avg_rag:.2f} | {avg_s2b:.2f} | {avg_wiki:.2f} | {best_of_3(avg_rag, avg_s2b, avg_wiki)} |
| 平均响应时间 | {avg_rag_t:.1f}s | {avg_s2b_t:.1f}s | {avg_wiki_t:.1f}s | {best_of_3(avg_rag_t, avg_s2b_t, avg_wiki_t, higher_better=False)} |
| 来源命中率 | {rag_hits}/{n} ({rag_hits/n*100:.0f}%) | {s2b_hits}/{n} ({s2b_hits/n*100:.0f}%) | {wiki_hits}/{n} ({wiki_hits/n*100:.0f}%) | {best_of_3(rag_hits, s2b_hits, wiki_hits)} |

## 按问题类型对比

"""
    # 按类型分组
    types = {}
    for r in results:
        t = r["type"]
        if t not in types:
            types[t] = {"rag": [], "s2b": [], "wiki": []}
        types[t]["rag"].append(r["rag"]["score"])
        types[t]["s2b"].append(r["s2b"]["score"])
        types[t]["wiki"].append(r["wiki"]["score"])

    report += "| 问题类型 | RAG 基础 | RAG S2B | Wiki | 优胜 |\n"
    report += "|----------|---------|---------|------|------|\n"
    for t, data in types.items():
        rs = sum(data["rag"]) / len(data["rag"])
        ss = sum(data["s2b"]) / len(data["s2b"])
        ws = sum(data["wiki"]) / len(data["wiki"])
        winner = best_of_3(rs, ss, ws)
        report += f"| {t} | {rs:.2f} | {ss:.2f} | {ws:.2f} | {winner} |\n"

    report += "\n## 逐题对比\n\n"
    report += "| # | 问题 | 类型 | RAG | S2B | Wiki | RAG命中 | S2B命中 | Wiki命中 |\n"
    report += "|---|------|------|-----|-----|------|---------|---------|----------|\n"
    for i, r in enumerate(results, 1):
        rh = "✅" if r["rag"]["source_hit"] else "❌"
        sh = "✅" if r["s2b"]["source_hit"] else "❌"
        wh = "✅" if r["wiki"]["source_hit"] else "❌"
        report += f"| {i} | {r['question']} | {r['type']} | {r['rag']['score']} | {r['s2b']['score']} | {r['wiki']['score']} | {rh} | {sh} | {wh} |\n"

    report += f"""
## 详细回答对比

"""
    for i, r in enumerate(results, 1):
        report += f"""### 问题 {i}: {r['question']}

**RAG 基础版** (评分: {r['rag']['score']}, 耗时: {r['rag']['time']}s, 来源: {r['rag']['sources']})
> {r['rag']['answer']}

**RAG Small-to-Big** (评分: {r['s2b']['score']}, 耗时: {r['s2b']['time']}s, 来源: {r['s2b']['sources']})
> {r['s2b']['answer']}

**LLM Wiki** (评分: {r['wiki']['score']}, 耗时: {r['wiki']['time']}s, 来源: {r['wiki']['sources']})
> {r['wiki']['answer']}

---

"""

    report += """## 架构对比分析

### RAG 基础版
- **检索**: 向量语义检索 (Embedding + ChromaDB)
- **粒度**: chunk (~300字)
- **上下文**: 直接使用匹配的 chunk 片段
- **优势**: 实现简单，语义匹配灵活
- **劣势**: chunk 切分丢失上下文；命座等边缘内容容易漏检

### RAG Small-to-Big
- **检索**: 向量语义检索 (同基础版)
- **粒度**: 检索用小 chunk，上下文用完整父文档
- **上下文**: 回溯到完整原始文档
- **优势**: 兼顾检索精度和上下文完整性；改动成本低
- **劣势**: 仍依赖 Embedding 质量；可能引入无关文档

### LLM Wiki v3
- **检索**: 多维索引精确匹配 (4层: 实体名→倒排索引→属性查询→内容兜底)
- **粒度**: 完整 Wiki 页面 (~2000字)
- **上下文**: LLM 预蒸馏的结构化 Wiki 页面
- **优势**: 上下文完整无损；索引精确无漂移；不依赖 Embedding
- **劣势**: 预处理阶段需要 LLM 蒸馏；索引需人工维护别名
"""

    return report


if __name__ == "__main__":
    run_comparison()