#!/usr/bin/env python3
"""Demo 场景切换脚本：修改 Mock 防火墙数据，演示三种合规情况与 Diff。

用法：
  python demo_scenarios.py compliant   # 情况一：全部合规
  python demo_scenarios.py violating   # 情况二：存在不合规（FW-001 SSH 公网开放等）
  python demo_scenarios.py insufficient # 情况三：证据不足（规则缺少 source 字段）
  python demo_scenarios.py diff        # 在 violating 基础上修改/增删规则（演示配置 Diff）

修改立即生效（Firewall MCP 每次请求重新加载文件）。
"""
import json
import sys
from pathlib import Path

DATA_FILE = Path(__file__).parent / "mock_data" / "firewall.json"

RULES_COMPLIANT = [
    {"id": "FW-001", "source": "10.0.0.0/8", "destination": "10.0.0.10", "protocol": "TCP", "port": 22, "action": "ALLOW", "description": "SSH 管理（仅内网）"},
    {"id": "FW-002", "source": "10.0.0.0/8", "destination": "10.0.0.20", "protocol": "TCP", "port": 3306, "action": "ALLOW", "description": "MySQL（内网）"},
    {"id": "FW-003", "source": "192.168.100.0/24", "destination": "10.0.0.30", "protocol": "TCP", "port": 3389, "action": "ALLOW", "description": "RDP（运维网段）"},
    {"id": "FW-004", "source": "10.10.1.0/24", "destination": "10.0.0.1", "protocol": "TCP", "port": 443, "action": "ALLOW", "description": "防火墙 Web 管理（仅管理网段）"},
    {"id": "FW-005", "source": "172.16.0.0/12", "destination": "10.0.0.40", "protocol": "TCP", "port": 8443, "action": "ALLOW", "description": "内部应用网关"},
    {"id": "FW-007", "source": "0.0.0.0/0", "destination": "10.0.0.60", "protocol": "TCP", "port": 443, "action": "ALLOW", "description": "对外 Web 服务"},
]

# 情况二：不合规（SSH/MySQL/RDP 公网开放）
RULES_VIOLATING = [
    {"id": "FW-001", "source": "0.0.0.0/0", "destination": "10.0.0.10", "protocol": "TCP", "port": 22, "action": "ALLOW", "description": "SSH 管理"},
    {"id": "FW-002", "source": "0.0.0.0/0", "destination": "10.0.0.20", "protocol": "TCP", "port": 3306, "action": "ALLOW", "description": "MySQL"},
    {"id": "FW-003", "source": "0.0.0.0/0", "destination": "10.0.0.30", "protocol": "TCP", "port": 3389, "action": "ALLOW", "description": "RDP 远程桌面"},
    {"id": "FW-004", "source": "10.10.1.0/24", "destination": "10.0.0.1", "protocol": "TCP", "port": 443, "action": "ALLOW", "description": "防火墙 Web 管理（仅管理网段）"},
    {"id": "FW-005", "source": "172.16.0.0/12", "destination": "10.0.0.40", "protocol": "TCP", "port": 8443, "action": "ALLOW", "description": "内部应用网关"},
    {"id": "FW-007", "source": "0.0.0.0/0", "destination": "10.0.0.60", "protocol": "TCP", "port": 443, "action": "ALLOW", "description": "对外 Web 服务"},
]

# 情况三：证据不足（缺少 source 等必需字段）
RULES_INSUFFICIENT = [
    {"id": "FW-001", "source": None, "destination": "10.0.0.10", "protocol": "TCP", "port": 22, "action": "ALLOW", "description": "SSH 管理（未记录来源）"},
    {"id": "FW-002", "source": "", "destination": "10.0.0.20", "protocol": "TCP", "port": 3306, "action": "ALLOW", "description": "MySQL（来源缺失）"},
    {"id": "FW-004", "source": "10.10.1.0/24", "destination": "10.0.0.1", "protocol": "TCP", "port": 443, "action": "ALLOW", "description": "防火墙 Web 管理"},
    {"id": "FW-005", "source": "172.16.0.0/12", "destination": "10.0.0.40", "protocol": "TCP", "port": 8443, "action": "ALLOW", "description": "内部应用网关"},
]

# Diff 演示：基于 violating 修改 FW-002、删除 FW-003、新增 FW-011
RULES_DIFF = [
    {"id": "FW-001", "source": "0.0.0.0/0", "destination": "10.0.0.10", "protocol": "TCP", "port": 22, "action": "ALLOW", "description": "SSH 管理"},
    {"id": "FW-002", "source": "10.0.0.0/8", "destination": "10.0.0.20", "protocol": "TCP", "port": 3306, "action": "ALLOW", "description": "MySQL（来源已收紧）"},
    {"id": "FW-004", "source": "10.10.1.0/24", "destination": "10.0.0.1", "protocol": "TCP", "port": 443, "action": "ALLOW", "description": "防火墙 Web 管理"},
    {"id": "FW-005", "source": "172.16.0.0/12", "destination": "10.0.0.40", "protocol": "TCP", "port": 8443, "action": "ALLOW", "description": "内部应用网关"},
    {"id": "FW-011", "source": "10.0.0.0/8", "destination": "10.0.0.80", "protocol": "TCP", "port": 8081, "action": "ALLOW", "description": "新业务系统"},
]

SCENARIOS = {
    "compliant": RULES_COMPLIANT,
    "violating": RULES_VIOLATING,
    "insufficient": RULES_INSUFFICIENT,
    "diff": RULES_DIFF,
}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in SCENARIOS:
        print(__doc__)
        sys.exit(1)

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    data["firewall"]["rules"] = SCENARIOS[sys.argv[1]]
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✅ 已切换到场景 [{sys.argv[1]}]，共 {len(SCENARIOS[sys.argv[1]])} 条规则。修改立即生效。")


if __name__ == "__main__":
    main()
