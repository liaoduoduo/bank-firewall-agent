// Backend BFF API 封装（前端只访问 Backend，不直接访问 agent-compose / PandaWiki / MCP）
// 默认同源相对路径：由 next.config.mjs 的 rewrites 转发到 backend，
// 浏览器端不再拼接 localhost（外部访问时 localhost 指向访客自己的机器）
const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "/bff";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    throw new Error(`API ${path} 失败: ${res.status}`);
  }
  return res.json();
}

export interface Expert {
  id: string;
  name: string;
  description: string;
}
export interface Conversation {
  id: string;
  title: string;
  expert_id: string;
  created_at: string;
  updated_at: string;
}
export interface Citation {
  standard_name: string;
  clause_id: string;
  content: string;
}
export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_events?: ToolEvent[];
  citations?: Citation[];
  created_at: string;
}
export interface ToolEvent {
  tool: string;
  display: string;
  result_brief?: string;
  status?: string;
}
export interface Directory {
  directory: string;
  version: string;
  source: string;
  document_count: number;
  clause_count: number;
}
export interface Firewall {
  firewall_id: string;
  name: string;
  vendor: string;
  model: string;
  rule_count: number;
}
export type ScanStatus = "COMPLIANT" | "NON_COMPLIANT" | "INSUFFICIENT_EVIDENCE";
export interface ScanItem {
  check_key: string;
  name: string;
  standard_name: string;
  chapter: string;
  clause_id: string;
  requirement: string;
  status: ScanStatus;
  evidence: string;
  matched_rules: string[];
  remediation: string;
}
export interface RuleDiff {
  id: string;
  source: string | null;
  destination: string;
  protocol: string;
  port: number;
  action: string;
  description: string;
}
export interface ConfigDiff {
  added: RuleDiff[];
  removed: RuleDiff[];
  modified: { rule_id: string; changes: { field: string; old: unknown; new: unknown }[] }[];
  summary: { added: number; removed: number; modified: number };
}
export interface ScanResult {
  id: string;
  baseline_id: string;
  baseline_name: string | null;
  firewall: {
    firewall_id: string;
    name: string;
    vendor: string;
    model: string;
    version: string;
    rule_count: number | null;
  };
  document_directory: string;
  document_version: string;
  summary: { total: number; compliant: number; non_compliant: number; insufficient: number };
  items: ScanItem[];
  config_diff: ConfigDiff | null;
  report_id: string | null;
  created_at: string;
}
export interface Baseline {
  id: string;
  name: string;
  display_name: string;
  document_directory: string;
  document_version: string;
  document_version_label: string;
  standard_source_label: string;
  document_count: number;
  clause_count: number;
  firewall_id: string;
  firewall_name: string;
  firewall_vendor: string;
  firewall_model: string;
  firewall_version: string;
  rule_count: number;
  hash: string;
  hash_short: string;
  created_at: string;
  previous_diff?: ConfigDiff & {
    previous_baseline_id: string;
    previous_created_at: string;
    same_standard_hash: boolean;
  };
  latest_scan?: {
    scan_id: string;
    summary: ScanResult["summary"];
    created_at: string;
  } | null;
  document_snapshot?: {
    source?: string;
    documents: {
      doc_id: string;
      name: string;
      chapter?: string;
      clauses?: { clause_id: string; content: string }[];
    }[];
  };
  firewall_snapshot?: {
    firewall?: Firewall & { version?: string; rules?: RuleDiff[] };
    rule_count?: number;
  };
}

export const api = {
  experts: () => req<Expert[]>("/experts"),
  conversations: () => req<Conversation[]>("/conversations"),
  messages: (cid: string) => req<ChatMessage[]>(`/conversations/${cid}/messages`),
  deleteConversation: (cid: string) =>
    fetch(`${API_BASE}/conversations/${cid}`, { method: "DELETE" }),
  renameConversation: (cid: string, title: string) =>
    fetch(`${API_BASE}/conversations/${cid}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }),
  directories: () => req<Directory[]>("/directories"),
  firewalls: () => req<Firewall[]>("/firewalls"),
  scan: (body: { directory?: string; firewall_id?: string; baseline_id?: string }) =>
    req<ScanResult>("/scan", { method: "POST", body: JSON.stringify(body) }),
  getScan: (id: string) => req<ScanResult>(`/scan/${id}`),
  baselines: () => req<Baseline[]>("/baselines"),
  createBaseline: (body: { directory: string; firewall_id: string; name?: string }) =>
    req<Baseline>("/baselines", { method: "POST", body: JSON.stringify(body) }),
  rescanBaseline: (id: string) =>
    req<ScanResult>(`/baselines/${id}/scan`, { method: "POST" }),
  reportDownloadUrl: (id: string) => `${API_BASE}/reports/${id}/download`,
};

/** Chat SSE：同源请求 /bff/chat，由 Next.js Route Handler 在服务端透传流。
 * 浏览器不会直接访问 backend:8000，也不经过会缓冲 SSE 的 rewrites。 */
export async function chatSSE(
  body: { conversation_id?: string; expert_id: string; message: string },
  handlers: {
    onConversation?: (d: { conversation_id: string; message_id: string }) => void;
    onToolStart?: (d: { tool: string; display: string }) => void;
    onToolResult?: (d: { tool: string; display: string; result_brief: string }) => void;
    onContent?: (text: string) => void;
    onCitation?: (c: Citation[]) => void;
    onDone?: () => void;
    onError?: (msg: string) => void;
  },
  signal?: AbortSignal
) {
  const res = await fetch("/bff/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    handlers.onError?.(`请求失败: ${res.status}`);
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const blocks = buf.split("\n\n");
    buf = blocks.pop() || "";
    for (const block of blocks) {
      const lines = block.split("\n");
      const event = lines.find((l) => l.startsWith("event:"))?.slice(6).trim();
      const dataLine = lines.find((l) => l.startsWith("data:"));
      if (!event || !dataLine) continue;
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      let data: any;
      try {
        data = JSON.parse(dataLine.slice(5).trim());
      } catch {
        data = dataLine.slice(5);
      }
      switch (event) {
        case "conversation": handlers.onConversation?.(data); break;
        case "tool_start": handlers.onToolStart?.(data); break;
        case "tool_result": handlers.onToolResult?.(data); break;
        case "content": handlers.onContent?.(String(data)); break;
        case "citation": handlers.onCitation?.(data); break;
        case "done": handlers.onDone?.(); break;
        case "error": handlers.onError?.(data?.message || String(data)); break;
      }
    }
  }
}
