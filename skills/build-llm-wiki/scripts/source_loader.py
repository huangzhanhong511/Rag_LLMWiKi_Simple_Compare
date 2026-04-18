"""
多源文档加载器
支持 MD / TXT / PDF / URL / GitHub / Wiki 等格式
"""

import os
import re
import glob
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def load_sources(
    source_dir: str,
    file_patterns: list[str] = None,
    recursive: bool = True,
) -> dict:
    """
    扫描目录，自动识别并加载各种格式的知识文档。

    Args:
        source_dir: 知识文档所在目录路径
        file_patterns: 文件匹配模式列表，默认 ["*.md", "*.txt"]
        recursive: 是否递归扫描子目录

    Returns:
        {
            "documents": [{"name", "content", "source_type", "source_path", "char_count"}],
            "stats": {"total_found", "loaded", "skipped", "by_type": {...}}
        }
    """
    if file_patterns is None:
        file_patterns = ["*.md", "*.txt", "*.pdf", "*.urls"]

    source_dir = os.path.abspath(source_dir)
    if not os.path.isdir(source_dir):
        raise FileNotFoundError(f"目录不存在: {source_dir}")

    # 1. 扫描文件
    files_found = []
    for pattern in file_patterns:
        if recursive:
            matches = glob.glob(os.path.join(source_dir, "**", pattern), recursive=True)
        else:
            matches = glob.glob(os.path.join(source_dir, pattern))
        files_found.extend(matches)

    # 去重并排序
    files_found = sorted(set(files_found))

    # 2. 加载文档
    documents = []
    skipped = []
    urls_to_load = []

    for fpath in files_found:
        ext = Path(fpath).suffix.lower()

        if ext == ".urls":
            # .urls 文件：逐行读取 URL
            urls = _parse_urls_file(fpath)
            urls_to_load.extend(urls)
            continue

        try:
            if ext in (".md", ".txt"):
                doc = _load_text_file(fpath)
            elif ext == ".pdf":
                doc = _load_pdf_file(fpath)
            else:
                logger.warning(f"不支持的文件格式，跳过: {fpath}")
                skipped.append(fpath)
                continue

            if doc and doc["content"].strip():
                documents.append(doc)
            else:
                logger.warning(f"空文件，跳过: {fpath}")
                skipped.append(fpath)
        except Exception as e:
            logger.warning(f"加载失败，跳过: {fpath} — {e}")
            skipped.append(fpath)

    # 3. 加载 URL（网页、GitHub、Wiki）
    for url_info in urls_to_load:
        try:
            doc = _load_url(url_info["url"])
            if doc and doc["content"].strip():
                documents.append(doc)
            else:
                skipped.append(url_info["url"])
        except Exception as e:
            logger.warning(f"URL 加载失败: {url_info['url']} — {e}")
            skipped.append(url_info["url"])

    # 4. 统计
    by_type = {}
    for doc in documents:
        t = doc["source_type"]
        by_type[t] = by_type.get(t, 0) + 1

    stats = {
        "total_found": len(files_found) + len(urls_to_load),
        "loaded": len(documents),
        "skipped": len(skipped),
        "by_type": by_type,
    }

    logger.info(f"扫描完成: 发现 {stats['total_found']} 个源，成功加载 {stats['loaded']} 个文档")

    return {"documents": documents, "stats": stats}


# ── 内部加载函数 ──────────────────────────────────────────


def _load_text_file(fpath: str) -> Optional[dict]:
    """加载 MD / TXT 文本文件"""
    encodings = ["utf-8", "gbk", "latin-1"]
    content = None
    for enc in encodings:
        try:
            with open(fpath, "r", encoding=enc) as f:
                content = f.read()
            break
        except (UnicodeDecodeError, UnicodeError):
            continue

    if content is None:
        raise ValueError(f"无法解码文件: {fpath}")

    ext = Path(fpath).suffix.lower()
    return {
        "name": Path(fpath).stem,
        "content": content,
        "source_type": "md" if ext == ".md" else "txt",
        "source_path": fpath,
        "char_count": len(content),
    }


def _load_pdf_file(fpath: str) -> Optional[dict]:
    """加载 PDF 文件，提取文本"""
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("需要安装 pdfplumber: pip install pdfplumber")

    text_parts = []
    with pdfplumber.open(fpath) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)

    content = "\n\n".join(text_parts)
    return {
        "name": Path(fpath).stem,
        "content": content,
        "source_type": "pdf",
        "source_path": fpath,
        "char_count": len(content),
    }


def _parse_urls_file(fpath: str) -> list[dict]:
    """解析 .urls 文件，返回 URL 列表"""
    urls = []
    with open(fpath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append({"url": line, "source_file": fpath})
    return urls


def _load_url(url: str) -> Optional[dict]:
    """加载 URL 内容（网页 / GitHub / Wiki）"""
    import requests

    url_type = _classify_url(url)

    if url_type == "github":
        return _load_github_url(url)
    elif url_type == "wiki":
        return _load_wiki_url(url)
    else:
        return _load_webpage(url)


def _classify_url(url: str) -> str:
    """识别 URL 类型"""
    if "github.com" in url:
        return "github"
    elif "wikipedia.org" in url or "fandom.com" in url or "wiki" in url.lower():
        return "wiki"
    else:
        return "webpage"


def _load_github_url(url: str) -> Optional[dict]:
    """加载 GitHub 内容"""
    import requests

    # 转换为 raw 内容 URL
    raw_url = url
    if "github.com" in url and "/blob/" in url:
        raw_url = url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    elif "github.com" in url and not any(x in url for x in ["/blob/", "/raw/", "/tree/"]):
        # 仓库根目录，尝试获取 README
        raw_url = url.rstrip("/") + "/raw/main/README.md"

    response = requests.get(raw_url, timeout=30)
    response.raise_for_status()

    # 从 URL 推断名称
    name = Path(url.rstrip("/")).stem
    if name in ("README", ""):
        parts = url.rstrip("/").split("/")
        name = parts[-1] if parts[-1] not in ("", "README.md") else parts[-2]

    return {
        "name": name,
        "content": response.text,
        "source_type": "github",
        "source_path": url,
        "char_count": len(response.text),
    }


def _load_wiki_url(url: str) -> Optional[dict]:
    """加载 Wiki 页面"""
    import requests
    from bs4 import BeautifulSoup

    response = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # 尝试提取 Wiki 正文
    content_div = (
        soup.find("div", {"id": "mw-content-text"})
        or soup.find("div", {"class": "mw-parser-output"})
        or soup.find("article")
        or soup.find("main")
    )

    if content_div:
        # 移除导航、脚注等
        for tag in content_div.find_all(["nav", "script", "style", "footer"]):
            tag.decompose()
        text = content_div.get_text(separator="\n", strip=True)
    else:
        text = soup.get_text(separator="\n", strip=True)

    # 从 URL 推断名称
    name = url.rstrip("/").split("/")[-1].replace("_", " ")

    return {
        "name": name,
        "content": text,
        "source_type": "wiki",
        "source_path": url,
        "char_count": len(text),
    }


def _load_webpage(url: str) -> Optional[dict]:
    """加载普通网页"""
    import requests
    from bs4 import BeautifulSoup

    response = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # 优先提取正文区域
    content = (
        soup.find("article")
        or soup.find("main")
        or soup.find("div", {"role": "main"})
        or soup.find("div", {"class": re.compile(r"content|article|post", re.I)})
    )

    if content:
        for tag in content.find_all(["nav", "script", "style", "footer", "header"]):
            tag.decompose()
        text = content.get_text(separator="\n", strip=True)
    else:
        text = soup.get_text(separator="\n", strip=True)

    # 获取标题
    title_tag = soup.find("title")
    name = title_tag.get_text(strip=True) if title_tag else url.rstrip("/").split("/")[-1]

    return {
        "name": name,
        "content": text,
        "source_type": "url",
        "source_path": url,
        "char_count": len(text),
    }