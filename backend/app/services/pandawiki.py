"""PandaWiki 标准 Adapter。

优先访问真实 PandaWiki（PANDAWIKI_URL）；不可用时自动降级读取
docs/standards/*.json 本地标准数据，保证 Demo 可运行。
两者返回结构一致：{directory, version, documents: [...]}
"""
import json
import logging
from pathlib import Path

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

# 本地标准缓存（导入脚本写入）
LOCAL_CACHE_DIR = settings.STANDARDS_DIR


async def fetch_standards(directory: str | None = None) -> dict:
    """获取标准目录内容（真实 PandaWiki 优先，失败降级本地）。"""
    try:
        return await _fetch_from_pandawiki(directory)
    except Exception as e:  # noqa: BLE001
        logger.warning("PandaWiki 不可用（%s），降级使用本地标准数据", e)
        return load_local_standards(directory)


async def _fetch_from_pandawiki(directory: str | None) -> dict:
    """调用真实 PandaWiki 开放 API 获取文档列表与内容。

    PandaWiki 部署后，通过 /api/v1 开放接口按节点读取文档。
    这里做通用尝试：按目录（节点）拉取文档与正文，结构化成统一格式。
    """
    base = settings.PANDAWIKI_URL.rstrip("/")
    headers = {}
    if settings.PANDAWIKI_API_KEY:
        headers["Authorization"] = f"Bearer {settings.PANDAWIKI_API_KEY}"
    async with httpx.AsyncClient(timeout=10, headers=headers) as client:
        # PandaWiki 开放 API：获取节点列表
        resp = await client.get(f"{base}/api/v1/nodes")
        resp.raise_for_status()
        nodes = resp.json().get("data", [])
        target = None
        for node in nodes:
            if directory and directory in str(node.get("name", "")):
                target = node
                break
        if target is None and nodes:
            target = nodes[0]
        if target is None:
            raise RuntimeError("PandaWiki 中没有找到标准目录")

        docs_resp = await client.get(
            f"{base}/api/v1/nodes/{target['id']}/documents"
        )
        docs_resp.raise_for_status()
        documents = []
        for doc in docs_resp.json().get("data", []):
            detail = await client.get(f"{base}/api/v1/documents/{doc['id']}")
            detail.raise_for_status()
            documents.append(detail.json().get("data", doc))
        return {"directory": target.get("name"), "documents": documents, "source": "pandawiki"}


def load_local_standards(directory: str | None = None) -> dict:
    """读取本地标准 JSON（与 PandaWiki 返回结构对齐）。"""
    files = sorted(LOCAL_CACHE_DIR.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"标准目录为空: {LOCAL_CACHE_DIR}")
    data = json.loads(files[0].read_text(encoding="utf-8"))
    if directory and directory not in data.get("directory", ""):
        # Demo 只有一个标准目录，直接返回
        pass
    data["source"] = "local"
    return data


def search_clauses(standards: dict, keyword: str) -> list[dict]:
    """按关键词检索标准条款（供 Agent 引用）。"""
    results = []
    kw = keyword.lower()
    for doc in standards.get("documents", []):
        for clause in doc.get("clauses", []):
            text = f"{doc['name']} {doc.get('chapter', '')} {clause['clause_id']} {clause['content']}"
            if kw in text.lower() or any(
                k in text for k in _expand_keywords(keyword)
            ):
                results.append(
                    {
                        "standard_name": doc["name"],
                        "chapter": doc.get("chapter", ""),
                        "clause_id": clause["clause_id"],
                        "content": clause["content"],
                    }
                )
    return results


def _expand_keywords(keyword: str) -> list[str]:
    """中英文关键词映射，提升检索命中率。"""
    mapping = {
        "SSH": ["SSH", "22"],
        "MySQL": ["MySQL", "3306", "数据库"],
        "RDP": ["RDP", "3389", "远程桌面"],
        "管理": ["管理", "443", "8443"],
        "公网": ["互联网", "公网", "0.0.0.0/0"],
    }
    out = []
    for k, vs in mapping.items():
        if k.lower() in keyword.lower() or any(v in keyword for v in vs):
            out.extend(vs)
    return out
