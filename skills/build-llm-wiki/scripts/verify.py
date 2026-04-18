"""
Wiki 知识库验证工具
检查完整性、索引质量、覆盖率，输出构建报告
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


def verify_wiki(
    wiki_dir: str,
    index_path: str = None,
    source_count: int = 0,
    distill_reports: list[dict] = None,
) -> dict:
    """
    对构建完成的 Wiki 知识库进行全面验证。

    Args:
        wiki_dir: Wiki 页面目录
        index_path: 索引文件路径
        source_count: 源文档数量（用于完整性对比）
        distill_reports: 各页面的蒸馏报告列表

    Returns:
        验证报告 dict
    """
    if index_path is None:
        index_path = os.path.join(wiki_dir, "wiki_index.json")

    report = {
        "wiki_dir": wiki_dir,
        "index_path": index_path,
        "verified_at": datetime.now().isoformat(),
        "issues": [],
    }

    # 1. 完整性验证
    wiki_files = sorted(Path(wiki_dir).glob("*.md"))
    wiki_count = len(wiki_files)
    report["wiki_count"] = wiki_count
    report["source_count"] = source_count

    if source_count > 0 and wiki_count < source_count:
        missing = source_count - wiki_count
        report["issues"].append(f"完整性: {missing} 个源文档未生成 Wiki 页面")

    # 2. 索引质量验证
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            index = json.load(f)

        pages_in_index = len(index.get("pages", {}))
        inverted_count = len(index.get("inverted", {}))

        report["index_stats"] = {
            "pages_in_index": pages_in_index,
            "inverted_entries": inverted_count,
        }

        # 检查每个 Wiki 页面是否有索引
        indexed_pages = set(index.get("pages", {}).keys())
        wiki_page_names = {wf.stem for wf in wiki_files}
        unindexed = wiki_page_names - indexed_pages
        if unindexed:
            report["issues"].append(f"索引: {len(unindexed)} 个页面未建立索引: {', '.join(unindexed)}")

        # 别名统计
        total_aliases = 0
        total_keywords = 0
        for pinfo in index.get("pages", {}).values():
            total_aliases += len(pinfo.get("aliases", []))
            total_keywords += len(pinfo.get("keywords", []))

        if pages_in_index > 0:
            report["index_stats"]["avg_aliases_per_page"] = round(total_aliases / pages_in_index, 1)
            report["index_stats"]["avg_keywords_per_page"] = round(total_keywords / pages_in_index, 1)
    else:
        report["issues"].append(f"索引文件不存在: {index_path}")
        report["index_stats"] = {}

    # 3. 覆盖率汇总
    if distill_reports:
        coverages = [r.get("coverage_rate", 0) for r in distill_reports]
        avg_coverage = sum(coverages) / len(coverages) if coverages else 0
        high_coverage = sum(1 for c in coverages if c >= 95)
        low_pages = [
            r.get("wiki_path", "unknown")
            for r in distill_reports
            if r.get("coverage_rate", 0) < 95
        ]

        report["coverage"] = {
            "avg_coverage": round(avg_coverage, 1),
            "high_count": high_coverage,
            "total_count": len(coverages),
            "low_pages": low_pages,
        }

        if avg_coverage < 95:
            report["issues"].append(f"覆盖率: 平均覆盖率 {avg_coverage:.1f}% 低于 95% 目标")
    else:
        report["coverage"] = {"avg_coverage": 0, "note": "无蒸馏报告"}

    # 4. 生成文本报告
    text_report = _format_report(report)
    report["text_report"] = text_report

    # 保存报告
    report_path = os.path.join(wiki_dir, "build_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(text_report)

    manifest_path = os.path.join(wiki_dir, "manifest.json")
    manifest = {
        "domain": index.get("metadata", {}).get("domain", "") if os.path.exists(index_path) else "",
        "built_at": report["verified_at"],
        "source_count": source_count,
        "wiki_count": wiki_count,
        "avg_coverage": report["coverage"].get("avg_coverage", 0),
        "index_entries": report.get("index_stats", {}).get("inverted_entries", 0),
        "wiki_dir": wiki_dir,
        "index_path": index_path,
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    logger.info(f"验证完成，报告已保存: {report_path}")
    return report


def _format_report(report: dict) -> str:
    """格式化文本报告"""
    lines = []
    lines.append("═" * 50)
    lines.append("  LLM Wiki 构建报告")
    lines.append("═" * 50)
    lines.append("")

    # 基本信息
    lines.append("📋 基本信息")
    lines.append(f"  Wiki 目录：{report.get('wiki_dir', 'N/A')}")
    lines.append(f"  源文档数：{report.get('source_count', 'N/A')}")
    lines.append(f"  Wiki 页面数：{report.get('wiki_count', 'N/A')}")
    lines.append(f"  验证时间：{report.get('verified_at', 'N/A')}")
    lines.append("")

    # 覆盖率
    cov = report.get("coverage", {})
    lines.append("📊 覆盖率")
    lines.append(f"  平均覆盖率：{cov.get('avg_coverage', 'N/A')}%")
    lines.append(f"  ≥95% 的页面：{cov.get('high_count', 'N/A')}/{cov.get('total_count', 'N/A')}")
    if cov.get("low_pages"):
        lines.append(f"  <95% 的页面：{', '.join(cov['low_pages'])}")
    lines.append("")

    # 索引统计
    idx = report.get("index_stats", {})
    lines.append("🔍 索引统计")
    lines.append(f"  索引页面数：{idx.get('pages_in_index', 'N/A')}")
    lines.append(f"  倒排条目数：{idx.get('inverted_entries', 'N/A')}")
    lines.append(f"  平均别名数/页面：{idx.get('avg_aliases_per_page', 'N/A')}")
    lines.append(f"  平均关键词/页面：{idx.get('avg_keywords_per_page', 'N/A')}")
    lines.append("")

    # 问题
    issues = report.get("issues", [])
    if issues:
        lines.append("⚠️  需关注")
        for issue in issues:
            lines.append(f"  - {issue}")
    else:
        lines.append("✅ 无问题发现")
    lines.append("")

    lines.append("═" * 50)
    return "\n".join(lines)