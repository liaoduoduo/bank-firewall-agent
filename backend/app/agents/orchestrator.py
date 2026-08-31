"""Agent 编排器。

优先将对话转发给 agent-compose（OpenAI-compatible /v1/chat/completions，
function-calling 由 agent-compose 内部执行）；不可用时降级为 Backend 内置编排：
直接用 OpenAI SDK + 两个工具（PandaWiki 检索 / Firewall MCP 查询）驱动 Agent，
SSE 事件（tool_start / tool_result / content / citation / done / error）两种模式一致。
"""
import asyncio
import json
import logging

import httpx

from ..config import settings
from ..services.firewall import FirewallClient
from ..services import pandawiki

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是某银行的「防火墙安全专家」。
职责：
1. 理解用户问题，必要时调用 search_standards 查询安全标准条款；
2. 调用 get_firewall_rules / get_firewall_rule 获取当前防火墙配置（只读）；
3. 将标准要求与实际配置对比，给出分析结论；
4. 所有结论必须引用具体标准（标准名称、条款编号、条款内容），禁止泛泛地说"根据相关标准"；
5. 证据不足时必须明确回答"证据不足，无法判断"，说明缺少什么证据，禁止猜测；
6. 你只能分析和给出整改建议，绝对不能修改防火墙；当用户要求修改时，说明系统不具备该能力并给出人工整改建议。
回答使用中文，简洁专业。"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_standards",
            "description": "在 PandaWiki 安全标准知识库中按关键词检索标准条款（返回标准名称、章节、条款编号、条款内容）",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "检索关键词，如 SSH、MySQL 3306、管理端口、公网",
                    }
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_firewall_rules",
            "description": "获取当前防火墙全部规则（只读，来自 Firewall MCP）",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_firewall_rule",
            "description": "按规则 ID 获取单条防火墙规则详情（只读）",
            "parameters": {
                "type": "object",
                "properties": {"rule_id": {"type": "string"}},
                "required": ["rule_id"],
            },
        },
    },
]

_firewall = FirewallClient()


async def _execute_tool(name: str, arguments: dict) -> tuple[str, list]:
    """执行工具调用，返回 (结果文本, 标准引用列表)。"""
    citations: list = []
    if name == "search_standards":
        standards = await pandawiki.fetch_standards()
        clauses = pandawiki.search_clauses(standards, arguments.get("keyword", ""))
        citations = [
            {
                "standard_name": c["standard_name"],
                "clause_id": c["clause_id"],
                "content": c["content"],
            }
            for c in clauses
        ]
        return json.dumps(clauses, ensure_ascii=False), citations
    if name == "get_firewall_rules":
        rules = await _firewall.get_rules()
        return json.dumps(rules, ensure_ascii=False), citations
    if name == "get_firewall_rule":
        rule = await _firewall.get_rule(arguments.get("rule_id", ""))
        return json.dumps(rule, ensure_ascii=False), citations
    return json.dumps({"error": f"未知工具 {name}"}), citations


def tool_display(name: str, arguments: dict) -> str:
    """Tool Activity 展示文案。"""
    if name == "search_standards":
        return f"查询 PandaWiki 标准知识库（关键词：{arguments.get('keyword', '')}）"
    if name == "get_firewall_rules":
        return "查询 Firewall MCP：获取当前防火墙全部规则"
    if name == "get_firewall_rule":
        return f"查询 Firewall MCP：获取规则 {arguments.get('rule_id', '')} 详情"
    return name


async def run_agent_compose(messages: list[dict]):
    """通过 agent-compose 运行（流式）。

    agent-compose 暴露 OpenAI-compatible 接口；工具在其内部执行。
    产出统一的 SSE 事件流。
    """
    base = settings.AGENT_COMPOSE_URL.rstrip("/")
    payload = {
        "model": settings.LLM_MODEL,
        "messages": messages,
        "stream": True,
    }
    headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}"} if settings.LLM_API_KEY else {}
    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream(
            "POST", f"{base}/v1/chat/completions", json=payload, headers=headers
        ) as resp:
            resp.raise_for_status()
            citations: list = []
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {})
                    # 工具事件（agent-compose 转发）
                    for tc in delta.get("tool_calls", []) or []:
                        fn = tc.get("function", {})
                        if fn.get("name"):
                            yield {
                                "event": "tool_start",
                                "data": {"tool": fn["name"], "display": fn["name"]},
                            }
                    if delta.get("content"):
                        yield {"event": "content", "data": delta["content"]}
                    # 引用（agent-compose 约定在 delta.citations）
                    if delta.get("citations"):
                        citations.extend(delta["citations"])
            if citations:
                yield {"event": "citation", "data": citations}


async def _llm_stream(llm_messages: list[dict], with_tools: bool):
    """直接用 httpx 调 OpenAI-compatible 流式接口，逐块解析 SSE。

    不用 openai SDK：其内置 httpx2/httpcore2 在本环境的流式转发有缓冲 bug。
    """
    body: dict = {
        "model": settings.LLM_MODEL,
        "messages": llm_messages,
        "stream": True,
        # 合规问答不需要长链路深度思考，关闭后显著缩短首字等待时间
        "thinking": {"type": "disabled"},
    }
    if with_tools:
        body["tools"] = TOOLS
    headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}"}
    base = settings.LLM_BASE_URL.rstrip("/")
    async with httpx.AsyncClient(timeout=180) as client:
        async with client.stream(
            "POST", f"{base}/chat/completions", json=body, headers=headers
        ) as resp:
            resp.raise_for_status()
            buf = ""
            async for raw in resp.aiter_text():
                buf += raw
                while "\n\n" in buf:
                    block, buf = buf.split("\n\n", 1)
                    for line in block.split("\n"):
                        if not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            return
                        try:
                            yield json.loads(payload)
                        except json.JSONDecodeError:
                            continue


async def run_builtin(messages: list[dict]):
    """Backend 内置编排：并行预取两个只读数据源，再做一次 LLM 流式分析。

    对本项目固定专家而言，标准和防火墙是每次判断必需的数据。直接并行查询可省掉
    一轮“让 LLM 决定调用什么工具”的等待，同时 Tool Activity 从请求开始即实时可见。
    """
    from ..services import pandawiki as pw

    last_user = next(
        (m["content"] for m in reversed(messages) if m["role"] == "user"), ""
    )
    standard_display = f"查询 PandaWiki 标准知识库（问题：{last_user[:24]}）"
    firewall_display = "查询 Firewall MCP：获取当前防火墙全部规则"

    yield {
        "event": "tool_start",
        "data": {"tool": "search_standards", "display": standard_display},
    }
    yield {
        "event": "tool_start",
        "data": {"tool": "get_firewall_rules", "display": firewall_display},
    }

    # 两个外部数据源并行获取，避免串行等待
    standards_task = asyncio.create_task(pw.fetch_standards())
    firewall_task = asyncio.create_task(_firewall.get_snapshot())
    standards = await standards_task
    hits = _relevant_clauses(standards, last_user)
    citations = [
        {
            "standard_name": c["standard_name"],
            "clause_id": c["clause_id"],
            "content": c["content"],
        }
        for c in hits
    ]
    standard_result = {
        "tool": "search_standards",
        "display": standard_display,
        "result_brief": f"找到 {len(citations)} 条与问题直接相关的标准条款",
    }
    yield {"event": "tool_result", "data": standard_result}

    snapshot = await firewall_task
    firewall = snapshot["firewall"]
    rules = firewall.get("rules", [])
    firewall_result = {
        "tool": "get_firewall_rules",
        "display": firewall_display,
        "result_brief": f"获取到 {len(rules)} 条防火墙规则",
    }
    yield {"event": "tool_result", "data": firewall_result}

    evidence = {
        "standards": hits,
        "firewall": {
            "firewall_id": firewall.get("firewall_id"),
            "name": firewall.get("name"),
            "rules": rules,
        },
    }
    evidence_prompt = (
        "以下是本轮通过只读工具取得的完整证据。请仅依据这些证据回答最后一个用户问题；"
        "引用具体条款，缺少证据时必须说明证据不足。不得声称已修改或将自动修改防火墙。\n"
        + json.dumps(evidence, ensure_ascii=False)
    )
    llm_messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": evidence_prompt},
        *messages,
    ]

    async for chunk in _llm_stream(llm_messages, with_tools=False):
        choices = chunk.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        if delta.get("content"):
            yield {"event": "content", "data": delta["content"]}

    if citations:
        yield {"event": "citation", "data": citations}
    yield {
        "event": "meta",
        "data": {"tool_events": [
            {**standard_result, "status": "done"},
            {**firewall_result, "status": "done"},
        ]},
    }


def _brief(result_text: str) -> str:
    """工具结果摘要（Tool Activity 折叠区展示）。"""
    try:
        data = json.loads(result_text)
    except json.JSONDecodeError:
        return result_text[:120]
    if isinstance(data, list):
        if data and isinstance(data[0], dict) and "clause_id" in data[0]:
            names = {d.get("standard_name", "") for d in data}
            return f"找到 {len(data)} 条标准条款：" + "、".join(names)
        return f"获取到 {len(data)} 条防火墙规则"
    if isinstance(data, dict) and "id" in data:
        return f"规则 {data['id']}: {data.get('source')} → {data.get('destination')}:{data.get('port')} {data.get('action')}"
    return result_text[:120]


async def run(messages: list[dict]):
    """统一入口：AGENT_COMPOSE_URL 显式指向对话端点时走 agent-compose，
    否则直接用 Backend 内置编排（LLM function calling，无 Key 时降级规则模式）。"""
    # agent-compose daemon 不提供 /v1/chat/completions 对话端点（它是沙箱编排器），
    # 只有显式配置了对话服务的 URL 才尝试，避免每次请求浪费数秒在 404 上
    ac_url = settings.AGENT_COMPOSE_URL.rstrip("/")
    if ac_url and not ac_url.endswith(":8210") and ac_url != "http://localhost:8210":
        try:
            async for evt in run_agent_compose(messages):
                yield evt
            return
        except Exception as e:  # noqa: BLE001
            logger.warning("agent-compose 不可用（%s），降级为 Backend 内置编排", e)
    if not settings.LLM_API_KEY or settings.LLM_API_KEY == "EMPTY":
        logger.warning("未配置 LLM_API_KEY，降级为规则模式（保证 Demo 工具链路可演示）")
        async for evt in run_rule_based(messages):
            yield evt
        return
    async for evt in run_builtin(messages):
        yield evt


async def run_rule_based(messages: list[dict]):
    """规则降级模式：无 LLM 时仍走完整工具链（PandaWiki + Firewall MCP）并基于
    合规引擎生成回答，保证 Demo 闭环可运行。回答中明确标注当前为降级模式。"""
    from ..services.compliance import run_scan as run_compliance_scan
    from ..services import pandawiki as pw

    last_user = next(
        (m["content"] for m in reversed(messages) if m["role"] == "user"), ""
    )

    # 工具1：查询标准（规则模式：检索与问题相关的条款，无命中则取全部）
    yield {
        "event": "tool_start",
        "data": {"tool": "search_standards", "display": tool_display("search_standards", {"keyword": last_user[:20]})},
    }
    standards = await pw.fetch_standards()
    hits = pw.search_clauses(standards, last_user) or _all_clauses(standards)
    citations = [
        {
            "standard_name": c["standard_name"],
            "clause_id": c["clause_id"],
            "content": c["content"],
        }
        for c in hits
    ]
    yield {
        "event": "tool_result",
        "data": {
            "tool": "search_standards",
            "display": "查询 PandaWiki 标准知识库",
            "result_brief": f"找到 {len(citations)} 条标准条款" + (
                f"：《{standards['documents'][0]['name']}》" if standards.get("documents") else ""
            ),
        },
    }

    # 工具2：查询防火墙
    yield {
        "event": "tool_start",
        "data": {"tool": "get_firewall_rules", "display": tool_display("get_firewall_rules", {})},
    }
    snapshot = await _firewall.get_snapshot()
    rules = snapshot["firewall"]["rules"]
    yield {
        "event": "tool_result",
        "data": {
            "tool": "get_firewall_rules",
            "display": "查询 Firewall MCP：获取当前防火墙全部规则",
            "result_brief": f"获取到 {len(rules)} 条防火墙规则",
        },
    }

    # 基于合规引擎逐项分析
    result = run_compliance_scan(standards, snapshot["firewall"])
    lines = [
        "正在分析……",
        "",
        f"针对您的问题「{last_user[:40]}」，我查询了标准知识库与当前防火墙配置（{snapshot['firewall'].get('name', '')}，共 {len(rules)} 条规则），分析如下：",
        "",
    ]
    for item in result["items"]:
        status_text = {
            "COMPLIANT": "✅ 合规",
            "NON_COMPLIANT": "❌ 不合规",
            "INSUFFICIENT_EVIDENCE": "⚠️ 证据不足，无法判断",
        }[item["status"]]
        lines.append(f"**{item['name']}**：{status_text}")
        lines.append(f"- 依据：《{item['standard_name']}》第 {item['clause_id']} 条——{item['requirement']}")
        lines.append(f"- 实际情况：{item['evidence']}")
        if item["remediation"]:
            lines.append(f"- 整改建议：{item['remediation']}")
        lines.append("")
    lines.append(
        f"汇总：总检查项 {result['summary']['total']}，合规 {result['summary']['compliant']}，"
        f"不合规 {result['summary']['non_compliant']}，证据不足 {result['summary']['insufficient']}。"
    )
    lines.append("")
    lines.append("> 注：当前为规则降级模式（未配置 LLM API Key）。配置 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL 后可获得对话式专家回答。")

    if citations:
        yield {"event": "citation", "data": citations}
    for line in lines:
        yield {"event": "content", "data": line + "\n"}


def _all_clauses(standards: dict) -> list[dict]:
    """规则模式兜底：检索无命中时返回全部条款（PandaWiki 文档需解析 content）。"""
    from ..services.pandawiki import parse_clauses

    out = []
    for d in standards.get("documents", []):
        clauses = d.get("clauses")
        if clauses is None:
            clauses = parse_clauses(d.get("content", ""))
        for c in clauses:
            out.append(
                {
                    "standard_name": d["name"],
                    "chapter": d.get("chapter", ""),
                    "clause_id": c["clause_id"],
                    "content": c["content"],
                }
            )
    return out


def _relevant_clauses(standards: dict, question: str) -> list[dict]:
    """提取与问题直接相关的条款；无命中时才回退全部条款。"""
    from ..services.pandawiki import search_clauses

    hits = search_clauses(standards, question)
    if hits:
        return hits
    # 从自然语言问题识别安全对象，避免整个句子无法命中
    keyword_groups = {
        "SSH": ("ssh", "22"),
        "MySQL": ("mysql", "3306", "数据库"),
        "RDP": ("rdp", "3389", "远程桌面"),
        "管理端口": ("管理端口", "管理网段"),
        "公网": ("公网", "互联网", "0.0.0.0/0"),
    }
    lower = question.lower()
    for keyword, variants in keyword_groups.items():
        if any(v.lower() in lower for v in variants):
            hits.extend(search_clauses(standards, keyword))
    if hits:
        unique = {}
        for item in hits:
            unique[(item["standard_name"], item["clause_id"])] = item
        return list(unique.values())
    return _all_clauses(standards)
