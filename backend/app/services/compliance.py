"""合规检查引擎。

核心原则：
1. 证据不足时不得强行判定 → INSUFFICIENT_EVIDENCE
2. 只做检查，不做任何修改
"""
import ipaddress
import logging

logger = logging.getLogger(__name__)

COMPLIANT = "COMPLIANT"
NON_COMPLIANT = "NON_COMPLIANT"
INSUFFICIENT = "INSUFFICIENT_EVIDENCE"


def _is_public_source(source: str | None) -> bool | None:
    """判断来源是否为公网（任意地址）。

    返回 None 表示证据不足（无法判断）。
    """
    if source is None or str(source).strip() == "":
        return None  # 没有来源信息 → 证据不足
    s = str(source).strip()
    if s in ("0.0.0.0/0", "any", "ANY", "anywhere"):
        return True
    if "," in s:
        # 多个来源：任一为公网任意地址即视为公网开放
        return any(_is_public_source(x) for x in s.split(","))
    try:
        net = ipaddress.ip_network(s, strict=False)
        return net.num_addresses >= 2**32  # IPv4 全网段
    except ValueError:
        return None  # 无法解析 → 证据不足


def _is_private_source(source: str | None) -> bool | None:
    """判断来源是否限定为内网/指定网段。返回 None 表示证据不足。"""
    if source is None or str(source).strip() == "":
        return None
    s = str(source).strip()
    if _is_public_source(s):
        return False
    try:
        net = ipaddress.ip_network(s, strict=False)
        return net.is_private
    except ValueError:
        return None


def check_port_not_public(clause: dict, rules: list[dict], params: dict) -> dict:
    """检查类型：端口不得暴露公网（SSH 22 / MySQL 3306 / RDP 3389）。"""
    ports = params.get("ports", [])
    protocol = params.get("protocol", "TCP")
    matched = []
    for rule in rules:
        if rule.get("action") != "ALLOW":
            continue
        if rule.get("protocol", "").upper() != protocol.upper():
            continue
        if rule.get("port") in ports:
            matched.append(rule)

    if not matched:
        return {
            "status": COMPLIANT,
            "evidence": "未发现放行该端口的 ALLOW 规则",
            "matched_rules": [],
        }

    violating, unknown = [], []
    for rule in matched:
        public = _is_public_source(rule.get("source"))
        if public is None:
            unknown.append(rule)
        elif public:
            violating.append(rule)

    if violating:
        return {
            "status": NON_COMPLIANT,
            "evidence": _format_violation(violating),
            "matched_rules": [r["id"] for r in matched],
        }
    if unknown:
        return {
            "status": INSUFFICIENT,
            "evidence": "发现放行该端口的规则，但规则未提供来源 IP 限制信息，无法判断是否暴露公网",
            "matched_rules": [r["id"] for r in unknown],
        }
    return {
        "status": COMPLIANT,
        "evidence": f"放行该端口的 {len(matched)} 条规则均已限制来源网段",
        "matched_rules": [r["id"] for r in matched],
    }


def check_source_restriction(clause: dict, rules: list[dict], params: dict) -> dict:
    """检查类型：管理端口来源限制（须指定管理网段）。"""
    ports = params.get("ports", [])
    matched = [r for r in rules if r.get("action") == "ALLOW" and r.get("port") in ports]
    if not matched:
        return {
            "status": INSUFFICIENT,
            "evidence": "当前防火墙数据中没有识别到防火墙自身管理端口相关规则，无法判断",
            "matched_rules": [],
        }

    violating, unknown, ok = [], [], []
    for rule in matched:
        public = _is_public_source(rule.get("source"))
        private = _is_private_source(rule.get("source"))
        if public is None or private is None:
            unknown.append(rule)
        elif public:
            violating.append(rule)
        else:
            ok.append(rule)

    if violating:
        return {
            "status": NON_COMPLIANT,
            "evidence": _format_violation(violating),
            "matched_rules": [r["id"] for r in matched],
        }
    if unknown:
        return {
            "status": INSUFFICIENT,
            "evidence": "管理端口规则缺少完整来源 IP 限制信息，无法判断是否仅允许指定管理网段访问",
            "matched_rules": [r["id"] for r in unknown],
        }
    return {
        "status": COMPLIANT,
        "evidence": f"管理端口 {len(ok)} 条规则均来自受限网段",
        "matched_rules": [r["id"] for r in ok],
    }


def check_source_required(clause: dict, rules: list[dict], params: dict) -> dict:
    """检查类型：ALLOW 规则必须明确来源。"""
    missing = [r for r in rules if r.get("action") == "ALLOW" and not r.get("source")]
    if missing:
        return {
            "status": NON_COMPLIANT,
            "evidence": "以下 ALLOW 规则未填写来源地址（source）：" + ", ".join(
                r["id"] for r in missing
            ),
            "matched_rules": [r["id"] for r in missing],
        }
    return {
        "status": COMPLIANT,
        "evidence": f"全部 {len(rules)} 条规则均已明确来源地址",
        "matched_rules": [],
    }


def check_evidence_notes(clause: dict, rules: list[dict], params: dict) -> dict:
    """检查类型：需要变更记录等额外证据才能判断的项 → 默认证据不足。"""
    ports = params.get("ports", [])
    matched = [r for r in rules if r.get("port") in ports and r.get("action") == "ALLOW"]
    return {
        "status": INSUFFICIENT,
        "evidence": (
            f"发现 {len(matched)} 条面向公网的服务发布规则（端口 {ports}），"
            "但当前防火墙数据不包含变更审批与业务必要性记录，无法判断是否符合条款要求"
        ),
        "matched_rules": [r["id"] for r in matched],
    }


CHECKERS = {
    "port_not_public": check_port_not_public,
    "source_restriction": check_source_restriction,
    "source_required": check_source_required,
    "evidence_notes": check_evidence_notes,
}


def _format_violation(rules: list[dict]) -> str:
    parts = []
    for r in rules:
        parts.append(
            f"{r['id']}: source={r.get('source')} → {r.get('destination')}:{r.get('port')}"
            f" ({r.get('protocol')}) {r.get('action')}"
        )
    return "；".join(parts)


def run_scan(standards: dict, firewall: dict) -> dict:
    """执行合规扫描：标准快照 + 防火墙配置 → 逐项检查结果。"""
    rules = firewall.get("rules", [])
    items = []
    for doc in standards.get("documents", []):
        # PandaWiki 文档从 content 解析条款（含推断的 check_type）；本地 JSON 直接用 clauses
        from .pandawiki import parse_clauses

        doc_clauses = doc.get("clauses")
        if doc_clauses is None:
            doc_clauses = parse_clauses(doc.get("content", ""))
        for clause in doc_clauses:
            clause = {**clause, "_std_name": doc["name"]}  # 供整改建议引用
            checker = CHECKERS.get(clause.get("check_type"))
            item = {
                "check_key": clause.get("check_key"),
                "name": _check_name(clause.get("check_key")),
                "standard_name": doc["name"],
                "chapter": doc.get("chapter", ""),
                "clause_id": clause["clause_id"],
                "requirement": clause["content"],
                "matched_rules": [],
                "evidence": "",
                "remediation": "",
            }
            if checker is None:
                item.update(
                    status=INSUFFICIENT,
                    evidence=f"检查类型 {clause.get('check_type')} 暂不支持自动判定，无法判断",
                )
            else:
                result = checker(clause, rules, clause.get("params", {}))
                item.update(
                    status=result["status"],
                    evidence=result["evidence"],
                    matched_rules=result.get("matched_rules", []),
                    remediation=_remediation(result["status"], clause),
                )
            items.append(item)

    summary = {
        "total": len(items),
        "compliant": sum(1 for i in items if i["status"] == COMPLIANT),
        "non_compliant": sum(1 for i in items if i["status"] == NON_COMPLIANT),
        "insufficient": sum(1 for i in items if i["status"] == INSUFFICIENT),
    }
    return {"items": items, "summary": summary}


def _check_name(check_key: str) -> str:
    names = {
        "ssh_public_exposure": "SSH 公网访问检查",
        "mysql_public_exposure": "MySQL 3306 公网暴露检查",
        "rdp_public_exposure": "RDP 3389 公网暴露检查",
        "fw_management_source_restriction": "防火墙管理端口来源限制",
        "allow_rule_source_required": "ALLOW 规则来源完整性",
        "public_service_necessity": "公网服务发布必要性",
    }
    return names.get(check_key, check_key)


def _remediation(status: str, clause: dict) -> str:
    """整改建议（仅建议，绝不自动修改）。"""
    if status == COMPLIANT:
        return ""
    if status == INSUFFICIENT:
        return "建议补充防火墙来源 IP 限制信息或相关审批记录后重新扫描。"
    return f"建议依据《{clause.get('_std_name', '')}》{clause['clause_id']} 条款要求进行整改，限制访问来源或关闭不必要的端口放行。（系统仅给出建议，不会自动修改防火墙）"
