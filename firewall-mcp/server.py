"""Mock Firewall MCP Server

模拟真实防火墙，只提供只读工具。
- Mock 数据保存在 mock_data/firewall.json，修改后立即生效（每次请求重新加载），
  方便演示：首次扫描 → 修改配置 → 重新扫描 → 查看 Diff。
- 严禁提供任何修改防火墙的工具（modify/delete/update/create 均不存在）。
"""
import json
import time
from pathlib import Path

from fastmcp import FastMCP

DATA_FILE = Path(__file__).parent / "mock_data" / "firewall.json"

mcp = FastMCP("firewall-mcp")


def _load() -> dict:
    """每次请求都从磁盘重新加载 Mock 数据，方便演示时热修改。"""
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


@mcp.tool
def get_firewall_config() -> dict:
    """获取防火墙基本信息（ID、名称、版本、管理模式等）。"""
    data = _load()
    return data["firewall"]


@mcp.tool
def get_firewall_rules() -> list[dict]:
    """获取当前防火墙全部安全规则列表。"""
    data = _load()
    return data["firewall"]["rules"]


@mcp.tool
def get_firewall_rule(rule_id: str) -> dict:
    """按规则 ID 获取单条防火墙规则的详细信息。"""
    data = _load()
    for rule in data["firewall"]["rules"]:
        if rule["id"] == rule_id:
            return rule
    return {"error": f"规则 {rule_id} 不存在"}


@mcp.tool
def get_firewall_snapshot() -> dict:
    """获取防火墙完整配置快照（信息 + 全部规则 + 时间戳）。"""
    data = _load()
    return {
        "firewall": data["firewall"],
        "snapshot_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "rule_count": len(data["firewall"]["rules"]),
    }


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8002)
