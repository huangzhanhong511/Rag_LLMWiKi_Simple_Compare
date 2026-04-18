"""
LLM Wiki Builder — 主 Pipeline
一键执行：扫描 → 领域分析 → 蒸馏 → 索引 → 验证
"""

import os
import time
import logging

from skills.build_llm_wiki.tools import llm_backend
from skills.build_llm_wiki.tools.source_loader import load_sources
from skills.build_llm_wiki.tools.distiller import analyze_domain, distill_document
from skills.build_llm_wiki.tools.indexer import build_wiki_index
from skills.build_llm_wiki.tools.verify import verify_wiki

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def build_wiki(
    source_dir: str,
    output_dir: str = None,
    domain_hint: str = "",
    file_patterns: list[str] = None,
    llm_provider: str = None,
    llm_model: str = None,
):
    """
    一键构建 LLM Wiki 知识库。

    Args:
        source_dir: 知识文档目录
        output_dir: Wiki 输出目录（默认 source_dir 同级的 wiki_output/）
        domain_hint: 领域提示（如 "原神角色百科"）
        file_patterns: 文件匹配模式
        llm_provider: LLM 提供商（覆盖环境变量）
        llm_model: LLM 模型名（覆盖环境变量）

    Returns:
        构建报告 dict
    """
    total_start = time.time()

    # 默认输出目录
    if output_dir is None:
        output_dir = os.path.join(os.path.dirname(source_dir.rstrip("/")), "wiki_output")

    wiki_dir = os.path.join(output_dir, "pages")
    index_path = os.path.join(output_dir, "wiki_index.json")

    logger.info("=" * 60)
    logger.info("  LLM Wiki Builder — 开始构建")
    logger.info("=" * 60)
    logger.info(f"  源目录: {source_dir}")
    logger.info(f"  输出目录: {output_dir}")
    if domain_hint:
        logger.info(f"  领域提示: {domain_hint}")

    # 配置 LLM
    if llm_provider or llm_model:
        llm_backend.configure(provider=llm_provider, model=llm_model)

    # ── Step 1: 扫描知识源 ────────────────────────────
    logger.info("\n📁 Step 1/5: 扫描知识源...")
    result = load_sources(source_dir, file_patterns=file_patterns)
    documents = result["documents"]
    stats = result["stats"]

    logger.info(f"  发现 {stats['total_found']} 个源，成功加载 {stats['loaded']} 个文档")
    logger.info(f"  格式分布: {stats['by_type']}")

    if not documents:
        logger.error("未找到任何文档，终止构建。")
        return {"error": "未找到任何文档", "source_dir": source_dir}

    # ── Step 2: 领域分析 ──────────────────────────────
    logger.info("\n🔍 Step 2/5: 领域分析...")
    domain_config = analyze_domain(documents, domain_hint=domain_hint)
    logger.info(f"  领域: {domain_config.get('domain', 'unknown')}")
    logger.info(f"  实体类型: {domain_config.get('entity_type', 'unknown')}")
    logger.info(f"  Wiki 章节: {[s['name'] for s in domain_config.get('wiki_template', {}).get('sections', [])]}")

    # ── Step 3: 蒸馏 ─────────────────────────────────
    logger.info(f"\n⚗️  Step 3/5: 蒸馏 ({len(documents)} 个文档)...")
    distill_reports = []
    for i, doc in enumerate(documents, 1):
        logger.info(f"\n--- [{i}/{len(documents)}] {doc['name']} ---")
        try:
            report = distill_document(
                raw_content=doc["content"],
                name=doc["name"],
                domain_config=domain_config,
                output_dir=wiki_dir,
            )
            distill_reports.append(report)
        except Exception as e:
            logger.error(f"蒸馏失败: {doc['name']} — {e}")
            distill_reports.append({
                "wiki_path": "",
                "facts_count": 0,
                "coverage_rate": 0,
                "issues": [str(e)],
                "time_elapsed": 0,
            })

    # ── Step 4: 索引构建 ──────────────────────────────
    logger.info("\n📑 Step 4/5: 构建索引...")
    try:
        full_index = build_wiki_index(
            wiki_dir=wiki_dir,
            output_path=index_path,
            domain_config=domain_config,
        )
        idx_meta = full_index.get("metadata", {})
        logger.info(f"  索引完成: {idx_meta.get('page_count', 0)} 页面, {idx_meta.get('inverted_entries', 0)} 倒排条目")
    except Exception as e:
        logger.error(f"索引构建失败: {e}")

    # ── Step 5: 验证 ──────────────────────────────────
    logger.info("\n✅ Step 5/5: 验证...")
    verification = verify_wiki(
        wiki_dir=wiki_dir,
        index_path=index_path,
        source_count=len(documents),
        distill_reports=distill_reports,
    )

    # 输出报告
    total_elapsed = time.time() - total_start
    logger.info(f"\n{'=' * 60}")
    logger.info(verification.get("text_report", ""))
    logger.info(f"\n总耗时: {total_elapsed:.1f} 秒")
    logger.info(f"Wiki 目录: {wiki_dir}")
    logger.info(f"索引文件: {index_path}")

    return {
        "wiki_dir": wiki_dir,
        "index_path": index_path,
        "domain_config": domain_config,
        "source_count": len(documents),
        "wiki_count": verification.get("wiki_count", 0),
        "avg_coverage": verification.get("coverage", {}).get("avg_coverage", 0),
        "total_elapsed": total_elapsed,
        "verification": verification,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="LLM Wiki Builder")
    parser.add_argument("source_dir", help="知识文档目录路径")
    parser.add_argument("--output", "-o", help="Wiki 输出目录")
    parser.add_argument("--domain", "-d", help="领域提示", default="")
    parser.add_argument("--provider", help="LLM 提供商")
    parser.add_argument("--model", help="LLM 模型名")

    args = parser.parse_args()

    build_wiki(
        source_dir=args.source_dir,
        output_dir=args.output,
        domain_hint=args.domain,
        llm_provider=args.provider,
        llm_model=args.model,
    )