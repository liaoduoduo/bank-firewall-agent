"""Firewall MCP 客户端。

通过 MCP HTTP 协议调用只读工具（get_firewall_*）。
Firewall MCP 不可用时降级直接读取 firewall-mcp/mock_data/firewall.json，
保证 Demo 可以在无 MCP 进程的情况下运行。
"""
import json
import logging
from pathlib import Path

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

_MCP_MSG_ID = 0


def _next_id() -> int:
    global _MCP_MSG_ID
    _MCP_MSG_ID += 1
    return _MCP_MSG_ID


class FirewallClient:
    """Firewall MCP 客户端（只读）。"""

    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or settings.FIREWALL_MCP_URL).rstrip("/")

    async def _call_tool(self, name: str, arguments: dict | None = None) -> object:
        """标准 MCP HTTP（streamable-http）JSON-RPC 调用。"""
        async with httpx.AsyncClient(timeout=30) as client:
            # 初始化会话
            init_body = {
                "jsonrpc": "2.0",
                "id": _next_id(),
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "bank-firewall-backend", "version": "1.0"},
                },
            }
            init_resp = await client.post(
                f"{self.base_url}/mcp", json=init_body,
                headers={"Accept": "application/json, text/event-stream"},
            )
            init_resp.raise_for_status()
            session_id = init_resp.headers.get("mcp-session-id", "")
            headers = {
                "Accept": "application/json, text/event-stream",
            }
            if session_id:
                headers["mcp-session-id"] = session_id

            body = {
                "jsonrpc": "2.0",
                "id": _next_id(),
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            }
            resp = await client.post(f"{self.base_url}/mcp", json=body, headers=headers)
            resp.raise_for_status()
            return self._parse_result(resp)

    @staticmethod
    def _parse_result(resp: httpx.Response) -> object:
        """解析 JSON 或 SSE 格式的 MCP 响应，取工具结果文本并转 JSON。"""
        text = resp.text
        # SSE 响应：提取 data: 行
        if text.startswith("event:") or "\ndata:" in text:
            data_lines = [
                line[5:].strip()
                for line in text.splitlines()
                if line.startswith("data:")
            ]
            payload = None
            for line in data_lines:
                try:
                    parsed = json.loads(line)
                    if "result" in parsed:
                        payload = parsed
                        break
                except json.JSONDecodeError:
                    continue
            if payload is None:
                raise RuntimeError(f"MCP 响应解析失败: {text[:200]}")
        else:
            payload = resp.json()

        result = payload.get("result", {})
        content = result.get("content", [])
        if content and content[0].get("type") == "text":
            raw = content[0]["text"]
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return raw
        return result

    # ---- 对外只读方法 ----
    async def get_config(self) -> dict:
        try:
            return await self._call_tool("get_firewall_config")
        except Exception as e:  # noqa: BLE001
            logger.warning("Firewall MCP 不可用（%s），降级读取本地 Mock 数据", e)
            return _load_local()["firewall"]

    async def get_rules(self) -> list[dict]:
        try:
            return await self._call_tool("get_firewall_rules")
        except Exception as e:  # noqa: BLE001
            logger.warning("Firewall MCP 不可用（%s），降级读取本地 Mock 数据", e)
            return _load_local()["firewall"]["rules"]

    async def get_rule(self, rule_id: str) -> dict:
        try:
            return await self._call_tool("get_firewall_rule", {"rule_id": rule_id})
        except Exception as e:  # noqa: BLE001
            logger.warning("Firewall MCP 不可用（%s），降级读取本地 Mock 数据", e)
            for r in _load_local()["firewall"]["rules"]:
                if r["id"] == rule_id:
                    return r
            return {"error": f"规则 {rule_id} 不存在"}

    async def get_snapshot(self) -> dict:
        try:
            return await self._call_tool("get_firewall_snapshot")
        except Exception as e:  # noqa: BLE001
            logger.warning("Firewall MCP 不可用（%s），降级读取本地 Mock 数据", e)
            fw = _load_local()["firewall"]
            return {"firewall": fw, "rule_count": len(fw["rules"])}


def _load_local() -> dict:
    """降级：直接读 Mock 数据文件（与 MCP 数据完全一致）。"""
    path = (
        Path(settings.STANDARDS_DIR).parent.parent
        / "firewall-mcp"
        / "mock_data"
        / "firewall.json"
    )
    return json.loads(path.read_text(encoding="utf-8"))
