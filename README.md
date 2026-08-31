# 银行防火墙 AI 合规助手（MVP Demo）

基于 AI 的防火墙安全合规检查系统：将安全标准导入 **PandaWiki** 知识库，使用 **Chaitin agent-compose** 编排 AI Agent，同时访问标准知识与防火墙（只读 MCP），提供自研 Chatbox 多轮对话与独立的合规扫描（基线 / 快照 / Diff / PDF 报告）。

## 核心原则

1. **只读**：Agent 只能查询、分析、判断、给出整改建议，不具备修改防火墙的任何能力
2. **证据不足不强行判定**：缺少来源 IP 等必需证据时输出「证据不足，无法判断」，禁止猜测
3. **基线冻结**：历史基线中的标准快照与防火墙快照不随当前数据变化

## 架构

```
Frontend (Next.js, 自研 Chatbox)
    ↓
FastAPI Backend (BFF，唯一入口)
    ↓
agent-compose (防火墙安全专家 Agent)
    ↓         ↓
PandaWiki   Firewall MCP (Mock, 只读)
```

Frontend 不直接访问 agent-compose / PandaWiki / Firewall MCP，全部请求经过 Backend。

## 目录结构

```
bank-firewall-agent/
├── frontend/          # Next.js + React + TS + Tailwind（Chatbox / 合规扫描 / 基线管理）
├── backend/           # FastAPI BFF（SSE、合规引擎、Diff、PDF、SQLite）
├── firewall-mcp/      # Mock Firewall MCP Server（FastMCP，4 个只读工具）
├── agent/             # agent-compose Agent 定义（firewall-security-expert）
├── docs/standards/    # Demo 标准数据（导入 PandaWiki 用）
├── reports/           # 生成的 PDF 报告
└── docker-compose.yml
```

## 快速启动

### 0. 环境变量

```bash
cp .env.example .env
# 编辑 .env，填入 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL（支持 Qwen / DeepSeek / OpenAI / vLLM 等 OpenAI-compatible 接口）
```

> 未配置 LLM Key 时系统自动降级为「规则模式」，工具链路（标准查询 + 防火墙查询 + 合规分析）仍完整可演示，回答会标注降级提示。

### 1. 启动 Firewall MCP（Mock 防火墙）

```bash
cd firewall-mcp
uv sync                      # 推荐：按 uv.lock 精确安装（需 uv）
# 或：pip install -r requirements.txt
uv run python server.py      # 监听 :8002
```

提供 4 个只读工具：`get_firewall_config` / `get_firewall_rules` / `get_firewall_rule` / `get_firewall_snapshot`。
Mock 数据在 `firewall-mcp/mock_data/firewall.json`，修改后立即生效（用于演示 Diff）。

### 2. 启动 PandaWiki（标准知识库）

按官方推荐方式 Docker 部署（https://github.com/chaitin/PandaWiki）：

```bash
# 官方 docker compose 部署（默认端口 9000）
git clone https://github.com/chaitin/PandaWiki.git && cd PandaWiki
docker compose up -d
```

启动后：
1. 打开 PandaWiki 管理台，创建知识库（如「银行安全标准」）
2. 建立目录节点：**网络安全 / 防火墙**
3. 导入标准文档 `docs/standards/bank-firewall-security-spec.json` 中的条款（标准名称 / 章节 / 条款编号 / 条款内容）
4. 在 `.env` 中配置 `PANDAWIKI_URL` 与 `PANDAWIKI_API_KEY`

> PandaWiki 未部署时，Backend 自动降级读取 `docs/standards/*.json` 本地标准数据，Demo 不受影响。

### 3. 启动 agent-compose（Agent 编排）

按官方推荐方式运行（https://github.com/chaitin/agent-compose）：

```bash
cd agent
docker compose up -d     # 监听 :8210，加载 firewall-security-expert Agent
```

Agent 定义见 `agent/firewall-security-expert/agent.yaml`（LLM 与 MCP 地址通过环境变量注入）。

> agent-compose 未运行时，Backend 自动降级为内置编排（同样驱动 PandaWiki + Firewall MCP 工具），SSE 事件流完全一致。

### 4. 启动 Backend

```bash
cd backend
uv sync                                              # 推荐：按 uv.lock 精确安装
# 或：pip install -r requirements.txt
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

> WeasyPrint 依赖系统库：Ubuntu 上需 `apt install libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf-2.0-0`。

### 5. 启动 Frontend

```bash
cd frontend
npm install
npm run dev              # http://localhost:3000
```

### 或：Docker 一键启动（frontend + backend + firewall-mcp）

```bash
cp .env.example .env
docker compose up -d --build
```

## Demo 演示流程

### 第一步：AI 助手多轮对话

1. 打开 http://localhost:3000，选择专家「防火墙安全专家」
2. 发送：`当前防火墙有没有公网开放 SSH？`
   - 观察 Tool Activity：查询 PandaWiki → 查询 Firewall MCP → 分析
   - 观察标准引用：《银行防火墙安全配置规范》第 5.2.1 条
3. 继续追问（多轮对话）：
   - `为什么？` → 引用 5.2.1 条款原文
   - `还有其他类似问题吗？` → 继续检查 3306 等端口
   - `把刚才的问题整理一下`

### 第二步：合规扫描

1. 左侧导航 →「合规扫描」
2. 选择标准目录（网络安全/防火墙）与防火墙（生产环境防火墙-001）→ 开始扫描
3. 查看三态结果：合规 / 不合规 / 证据不足；点击检查项查看标准条款 vs 实际配置
4. 下载 PDF 报告（firewall-compliance-report.pdf）

### 第三步：基线 / Diff / 重新扫描

```bash
cd firewall-mcp
python demo_scenarios.py violating    # 修改 Mock：FW-001 SSH 对公网开放
```

回到「基线管理」→ 对已有基线点击「重新扫描」：
- 标准使用基线冻结的快照（不随 PandaWiki 当前内容变化）
- 防火墙使用当前配置 → 展示配置 Diff（新增 / 删除 / 修改，含新旧值）
- 生成新的 PDF 报告

### Demo 场景脚本

```bash
python demo_scenarios.py compliant     # 情况一：全部合规（10.0.0.0/8 → TCP/22）
python demo_scenarios.py violating     # 情况二：不合规（0.0.0.0/0 → TCP/22）
python demo_scenarios.py insufficient  # 情况三：证据不足（规则缺少 source 字段）
python demo_scenarios.py diff          # 修改/增删规则（演示配置 Diff）
```

## API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/experts | 专家列表 |
| POST | /api/chat | 对话（SSE：tool_start/tool_result/content/citation/done/error） |
| GET | /api/conversations[/messages] | 会话与消息 |
| GET | /api/directories · /api/firewalls | 标准目录 / 防火墙 |
| POST | /api/scan | 合规扫描（自动创建基线） |
| GET | /api/scan/{id} | 扫描结果 |
| POST/GET | /api/baselines | 创建 / 列出基线 |
| GET | /api/baselines/{id} | 基线详情（含冻结快照） |
| POST | /api/baselines/{id}/scan | 历史基线重扫（冻结标准 + 当前配置 + Diff） |
| GET | /api/reports/{id}/download | 下载 PDF 报告 |

## 安全约束

- Firewall MCP 只有 4 个只读工具，不存在任何 modify/delete/update/create 类工具
- Agent system prompt 明确禁止修改防火墙，用户要求修改时只能给人工整改建议
- 合规引擎对缺少 source 等必需字段的规则输出 INSUFFICIENT_EVIDENCE，绝不猜测
- API Key 全部通过环境变量配置，禁止写死
