"""Agent 编排器。

优先将对话转发给 agent-compose（OpenAI-compatible /v1/chat/completions，
function-calling 由 agent-compose 内部执行）；不可用时降级为 Backend 内置编排：
直接用 OpenAI SDK + 两个工具（PandaWiki 检索 / Firewall MCP 查询）驱动 Agent，
SSE 事件（tool_start / tool_result / content / citation / done / error）两种模式一致。
"""
import json
import logging

import httpx
from openai import AsyncOpenAI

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


async def run_builtin(messages: list[dict]):
    """Backend 内置编排（降级模式）：OpenAI SDK + 手动工具循环。"""
    client = AsyncOpenAI(
        base_url=settings.LLM_BASE_URL,
        api_key=settings.LLM_API_KEY or "EMPTY",
    )
    llm_messages = [{"role": "system", "content": SYSTEM_PROMPT}, *messages]
    all_citations: list = []
    tool_events: list = []

    for _round in range(6):  # 最多 6 轮工具调用
        stream = await client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=llm_messages,
            tools=TOOLS,
            stream=True,
        )
        tool_calls_delta: dict[int, dict] = {}
        content_done = False
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta and delta.content:
                content_done = True
                yield {"event": "content", "data": delta.content}
            if delta and delta.tool_calls:
                for tc in delta.tool_calls:
                    agg = tool_calls_delta.setdefault(
                        tc.index, {"id": "", "name": "", "arguments": ""}
                    )
                    if tc.id:
                        agg["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            agg["name"] += tc.function.name
                        if tc.function.arguments:
                            agg["arguments"] += tc.function.arguments

        if not tool_calls_delta:
            break  # 没有工具调用 → 结束

        # 执行工具并回填
        assistant_tc = [
            {
                "id": v["id"] or f"call_{k}",
                "type": "function",
                "function": {"name": v["name"], "arguments": v["arguments"]},
            }
            for k, v in tool_calls_delta.items()
        ]
        llm_messages.append(
            {"role": "assistant", "content": None, "tool_calls": assistant_tc}
        )
        for tc in assistant_tc:
            try:
                args = json.loads(tc["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            yield {
                "event": "tool_start",
                "data": {"tool": tc["function"]["name"], "display": tool_display(tc["function"]["name"], args)},
            }
            result_text, citations = await _execute_tool(tc["function"]["name"], args)
            all_citations.extend(citations)
            evt = {
                "tool": tc["function"]["name"],
                "display": tool_display(tc["function"]["name"], args),
                "result_brief": _brief(result_text),
            }
            tool_events.append({**evt, "status": "done"})
            yield {"event": "tool_result", "data": evt}
            llm_messages.append(
                {"role": "tool", "tool_call_id": tc["id"], "content": result_text}
            )

    if all_citations:
        yield {"event": "citation", "data": all_citations}
    yield {"event": "meta", "data": {"tool_events": tool_events}}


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
    """统一入口：优先 agent-compose，失败自动降级内置编排（无 LLM Key 时进一步降级规则模式）。"""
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

    # 工具1：查询标准
    yield {
        "event": "tool_start",
        "data": {"tool": "search_standards", "display": tool_display("search_standards", {"keyword": last_user[:20]})},
    }
    standards = await pw.fetch_standards()
    citations = [
        {
            "standard_name": d["name"],
            "clause_id": c["clause_id"],
            "content": c["content"],
        }
        for d in standards.get("documents", [])
        for c in d.get("clauses", [])
    ]
    yield {
        "event": "tool_result",
        "data": {
            "tool": "search_standards",
            "display": "查询 PandaWiki 标准知识库",
            "result_brief": f"找到 {len(citations)} 条标准条款：《{standards['documents'][0]['name']}》",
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
