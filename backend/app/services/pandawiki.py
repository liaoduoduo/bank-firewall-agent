"""PandaWiki 标准 Adapter。

优先访问真实 PandaWiki（PANDAWIKI_URL）：
- 管理端 API（JWT 登录）拉取节点树与文档内容
- share/v1/chat/search 做语义检索（go-cap 工作量证明 captcha 自动求解）

不可用时自动降级读取 docs/standards/*.json 本地标准数据，保证 Demo 可运行。
两者返回结构一致：{directory, version, documents: [{name, chapter, clauses: [{clause_id, content}]}]}
"""
import json
import logging
import re
import ssl
import urllib.request
from pathlib import Path

import httpx

from ..config import settings
from .pw_captcha import get_valid_token

logger = logging.getLogger(__name__)

LOCAL_CACHE_DIR = settings.STANDARDS_DIR

# 跳过证书校验（Demo 自签名）
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE


class PandaWikiClient:
    """真实 PandaWiki 客户端（管理 API + 语义检索）。"""

    def __init__(self):
        self.base = settings.PANDAWIKI_URL.rstrip("/")
        self.token = ""
        self.kb_id = ""

    async def _login(self) -> str:
        """JWT 登录（PANDAWIKI_API_KEY 存的是 admin 密码，Demo 约定）。"""
        async with httpx.AsyncClient(verify=False, timeout=15) as client:
            resp = await client.post(
                f"{self.base}/api/v1/user/login",
                json={
                    "account": "admin",
                    "password": settings.PANDAWIKI_API_KEY,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            if not data.get("success"):
                raise RuntimeError(f"PandaWiki 登录失败: {data.get('message')}")
            return data["data"]["token"]

    async def _ensure_auth(self) -> None:
        if not self.token:
            self.token = await self._login()

    async def _kb_id(self, client: httpx.AsyncClient) -> str:
        if self.kb_id:
            return self.kb_id
        resp = await client.get(
            f"{self.base}/api/v1/knowledge_base/list",
            headers=self._headers(),
        )
        resp.raise_for_status()
        kbs = resp.json().get("data") or []
        if not kbs:
            raise RuntimeError("PandaWiki 中没有知识库")
        self.kb_id = kbs[0]["id"]
        return self.kb_id

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    async def fetch_standards(self) -> dict:
        """拉取知识库全部文档，解析出标准条款结构。"""
        await self._ensure_auth()
        async with httpx.AsyncClient(verify=False, timeout=30) as client:
            kb_id = await self._kb_id(client)
            resp = await client.get(
                f"{self.base}/api/v1/node/list",
                params={"kb_id": kb_id},
                headers=self._headers(),
            )
            resp.raise_for_status()
            nodes = resp.json().get("data") or []

            # 展平节点树，取文档（type=2）与目录路径（type=1）
            documents = []
            self._walk(nodes, [], documents)
            # node/list 不带 content，逐个取 detail
            for doc in documents:
                try:
                    detail = await client.get(
                        f"{self.base}/api/v1/node/detail",
                        params={"kb_id": kb_id, "id": doc["doc_id"]},
                        headers=self._headers(),
                    )
                    detail.raise_for_status()
                    doc["content"] = (
                        detail.json().get("data", {}).get("content") or ""
                    )
                except Exception as e:  # noqa: BLE001
                    logger.warning("获取文档 %s 内容失败: %s", doc["doc_id"], e)

        return {
            "directory": "PandaWiki 知识库",
            "version": "live",
            "documents": documents,
            "source": "pandawiki",
        }

    def _walk(self, nodes: list, path: list, out: list) -> None:
        for n in nodes:
            if n.get("type") == 2:  # 文档
                out.append(
                    {
                        "doc_id": n["id"],
                        "name": n.get("name", ""),
                        "chapter": "/".join(path) or "未分类",
                        "content": n.get("content") or "",
                    }
                )
            self._walk(n.get("children") or [], [*path, n.get("name", "")], out)

    def search(self, query: str) -> list[dict]:
        """语义检索（同步 urllib；captcha 求解 + 一次性 token）。"""
        if not self.kb_id:
            raise RuntimeError("需要先 fetch_standards 获取 kb_id")
        captcha = get_valid_token(self.base, self.kb_id, _SSL_CTX)
        req = urllib.request.Request(
            f"{self.base}/share/v1/chat/search",
            data=json.dumps({"message": query, "captcha_token": captcha}).encode(),
            headers={"Content-Type": "application/json", "X-KB-ID": self.kb_id},
            method="POST",
        )
        resp = urllib.request.urlopen(req, context=_SSL_CTX, timeout=60)
        data = json.loads(resp.read())
        if not data.get("success"):
            raise RuntimeError(f"PandaWiki 检索失败: {data.get('message')}")
        return data.get("data", {}).get("node_result") or []


_client: PandaWikiClient | None = None


def get_pandawiki() -> PandaWikiClient:
    global _client
    if _client is None:
        _client = PandaWikiClient()
    return _client


# ---------------- 兼容原有接口 ----------------

async def fetch_standards(directory: str | None = None) -> dict:
    """获取标准目录内容（真实 PandaWiki 优先，失败降级本地）。"""
    if settings.PANDAWIKI_API_KEY:  # 配置了密码才尝试真实服务
        try:
            return await get_pandawiki().fetch_standards()
        except Exception as e:  # noqa: BLE001
            logger.warning("PandaWiki 不可用（%s），降级使用本地标准数据", e)
    return load_local_standards(directory)


def load_local_standards(directory: str | None = None) -> dict:
    """读取本地标准 JSON（与 PandaWiki 返回结构对齐）。"""
    files = sorted(LOCAL_CACHE_DIR.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"标准目录为空: {LOCAL_CACHE_DIR}")
    data = json.loads(files[0].read_text(encoding="utf-8"))
    data["source"] = "local"
    return data


def parse_clauses(content: str) -> list[dict]:
    """从文档内容解析条款，兼容 markdown（### 第 x.x.x 条）与 HTML（<h3>第 x.x.x 条</h3>）。

    同时把本地标准 JSON 的 check_type/check_key/params 透传给合规引擎，
    真实 PandaWiki 文档没有这些字段时用关键词推断默认检查类型。
    """
    clauses = []
    if "<h" in content:  # HTML 格式（PandaWiki 编辑器存储格式）
        pattern = re.compile(
            r"<h\d>\s*第\s*([\d.]+)\s*条\s*</h\d>(.*?)(?=<h\d|\Z)", re.S
        )
        strip = _strip_html
    else:  # markdown
        pattern = re.compile(r"###\s*第\s*([\d.]+)\s*条\s*\n+(.*?)(?=\n###|\Z)", re.S)
        strip = lambda t: t.strip().replace("\n", " ")  # noqa: E731
    for m in pattern.finditer(content):
        text = strip(m.group(2))
        clauses.append(
            {
                "clause_id": m.group(1),
                "content": text,
                **_infer_check(m.group(1), text),
            }
        )
    return clauses


def _strip_html(html: str) -> str:
    """去掉 HTML 标签，保留文本。"""
    text = re.sub(r"<[^>]+>", "", html)
    import html as html_mod

    return html_mod.unescape(text).strip().replace("\n", " ")


def _infer_check(clause_id: str, content: str) -> dict:
    """从条款文本推断检查类型（真实 PandaWiki 文档无结构化参数时的兜底）。"""
    text = content
    if re.search(r"SSH|22\s*端口", text, re.I):
        return {"check_key": "ssh_public_exposure", "check_type": "port_not_public",
                "params": {"ports": [22], "protocol": "TCP"}}
    if re.search(r"MySQL|3306", text, re.I):
        return {"check_key": "mysql_public_exposure", "check_type": "port_not_public",
                "params": {"ports": [3306], "protocol": "TCP"}}
    if re.search(r"RDP|3389|远程桌面", text, re.I):
        return {"check_key": "rdp_public_exposure", "check_type": "port_not_public",
                "params": {"ports": [3389], "protocol": "TCP"}}
    if re.search(r"管理端口|管理网段", text):
        return {"check_key": "fw_management_source_restriction", "check_type": "source_restriction",
                "params": {"ports": [443, 8443, 22], "target": "firewall_itself"}}
    if re.search(r"来源地址|禁止留空|source", text):
        return {"check_key": "allow_rule_source_required", "check_type": "source_required",
                "params": {}}
    if re.search(r"变更记录|必要性", text):
        return {"check_key": "public_service_necessity", "check_type": "evidence_notes",
                "params": {"ports": [443, 80]}}
    return {"check_key": f"clause_{clause_id}", "check_type": "evidence_notes", "params": {}}


def search_clauses(standards: dict, keyword: str) -> list[dict]:
    """按关键词检索标准条款（供 Agent 引用）。"""
    results = []
    kw = keyword.lower()
    expand = _expand_keywords(keyword)
    for doc in standards.get("documents", []):
        # 本地 JSON 直接用 clauses（含 check_type）；PandaWiki 文档从 content 解析并推断
        clauses = doc.get("clauses")
        if clauses is None:
            clauses = parse_clauses(doc.get("content", ""))
        for clause in clauses:
            text = f"{doc['name']} {doc.get('chapter', '')} {clause['clause_id']} {clause['content']}"
            if kw in text.lower() or any(k in text for k in expand):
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
