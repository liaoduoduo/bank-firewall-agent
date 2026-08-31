"use client";

// AI 助手 Chatbox：会话列表 + 多轮对话 + SSE 流式 + Tool Activity + 标准引用
import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import {
  Send, Plus, MessageSquare, Trash2, Pencil, BookOpen,
  Server, ChevronDown, ChevronRight, ShieldCheck, Loader2, CheckCircle2,
} from "lucide-react";
import { api, chatSSE, type ChatMessage, type Conversation, type Expert } from "@/lib/api";
import { Button } from "@/components/ui";
import { cn } from "@/lib/utils";

interface StreamingState {
  content: string;
  toolEvents: { tool: string; display: string; result_brief?: string; status?: string }[];
  citations: ChatMessage["citations"];
  running: boolean;
  startedAt: number;
}

export default function ChatPage() {
  const [experts, setExperts] = useState<Expert[]>([]);
  const [expertId, setExpertId] = useState("firewall-security-expert");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [currentConv, setCurrentConv] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [stream, setStream] = useState<StreamingState | null>(null);
  const [toolsOpen, setToolsOpen] = useState(true);
  const scrollRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const loadConversations = useCallback(async () => {
    try {
      setConversations(await api.conversations());
    } catch { /* 后端未启动时静默 */ }
  }, []);

  useEffect(() => {
    api.experts().then((e) => { setExperts(e); if (e[0]) setExpertId(e[0].id); }).catch(() => {});
    loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    if (!currentConv) { setMessages([]); return; }
    api.messages(currentConv).then(setMessages).catch(() => setMessages([]));
  }, [currentConv]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages, stream?.content, stream?.toolEvents]);

  const send = async (text?: string) => {
    const msg = (text ?? input).trim();
    if (!msg || stream?.running) return;
    setInput("");
    setMessages((m) => [
      ...m,
      { id: `tmp-${Date.now()}`, role: "user", content: msg, created_at: new Date().toISOString() },
    ]);
    setStream({ content: "", toolEvents: [], citations: [], running: true, startedAt: Date.now() });
    setToolsOpen(true);

    const ac = new AbortController();
    abortRef.current = ac;
    let convForSave = currentConv;
    let streamedContent = "";
    let streamedTools: StreamingState["toolEvents"] = [];
    let streamedCitations: ChatMessage["citations"] = [];
    await chatSSE(
      { conversation_id: currentConv || undefined, expert_id: expertId, message: msg },
      {
        onConversation: (d) => {
          convForSave = d.conversation_id;
          setCurrentConv(d.conversation_id);
        },
        onToolStart: (d) => {
          const exists = streamedTools.some((t) => t.tool === d.tool);
          streamedTools = exists
            ? streamedTools.map((t) => (t.tool === d.tool ? { ...t, ...d, status: "running" } : t))
            : [...streamedTools, { ...d, status: "running" }];
          setStream((s) => s && { ...s, toolEvents: streamedTools });
        },
        onToolResult: (d) => {
          streamedTools = streamedTools.map((t) =>
            t.tool === d.tool ? { ...d, status: "done" } : t
          );
          setStream((s) => s && { ...s, toolEvents: streamedTools });
        },
        onContent: (t) => {
          streamedContent += t;
          setStream((s) => s && { ...s, content: streamedContent });
        },
        onCitation: (c) => {
          streamedCitations = c;
          setStream((s) => s && { ...s, citations: c });
        },
        onError: (m) =>
          setStream((s) => s && { ...s, content: s.content + `\n\n**出错：** ${m}` }),
      },
      ac.signal
    ).catch((e) => {
      if (e.name !== "AbortError")
        setStream((s) => s && { ...s, content: s.content + `\n\n**出错：** ${e.message}` });
    });

    abortRef.current = null;
    await loadConversations();
    if (convForSave) {
      try {
        const persistedMessages = await api.messages(convForSave);
        // 先写入服务端持久化消息，再清理流式占位，React 会在同一批次无缝替换
        setMessages(persistedMessages);
        setStream(null);
      } catch {
        // 持久化回读失败时，把流式结果固化为本地消息，绝不让回答闪退消失
        setMessages((current) => [
          ...current.filter((item) => item.id !== "streaming-fallback"),
          {
            id: "streaming-fallback",
            role: "assistant",
            content: streamedContent,
            tool_events: streamedTools,
            citations: streamedCitations,
            created_at: new Date().toISOString(),
          },
        ]);
        setStream(null);
      }
    } else {
      setStream(null);
    }
  };

  const newChat = () => {
    abortRef.current?.abort();
    setCurrentConv(null);
    setMessages([]);
    setStream(null);
  };

  const removeConv = async (id: string) => {
    await api.deleteConversation(id);
    if (id === currentConv) newChat();
    loadConversations();
  };

  const renameConv = async (id: string, oldTitle: string) => {
    const title = window.prompt("重命名对话", oldTitle);
    if (title && title.trim()) {
      await api.renameConversation(id, title.trim());
      loadConversations();
    }
  };

  const currentExpert = experts.find((e) => e.id === expertId);

  return (
    <div className="flex h-full">
      {/* 左侧：专家 + 会话列表 */}
      <div className="flex w-64 shrink-0 flex-col border-r bg-card">
        <div className="border-b p-3">
          <Button className="w-full" onClick={newChat}>
            <Plus className="h-4 w-4" /> 发起新对话
          </Button>
          <div className="mt-3">
            <div className="mb-1.5 px-1 text-xs font-medium text-muted-foreground">选择专家</div>
            <div className="space-y-1">
              {experts.map((e) => (
                <button
                  key={e.id}
                  onClick={() => setExpertId(e.id)}
                  className={cn(
                    "flex w-full items-start gap-2 rounded-md border px-3 py-2 text-left text-sm transition-colors",
                    expertId === e.id
                      ? "border-primary/40 bg-accent text-accent-foreground"
                      : "hover:bg-muted"
                  )}
                >
                  <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{e.name}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="px-4 pb-1 pt-3 text-xs font-medium text-muted-foreground">近期对话</div>
        <div className="flex-1 overflow-y-auto px-2 pb-3">
          {conversations.length === 0 && (
            <div className="mt-10 text-center text-sm text-muted-foreground">
              <MessageSquare className="mx-auto mb-2 h-8 w-8 opacity-30" />
              暂无对话
            </div>
          )}
          {conversations.map((c) => (
            <div
              key={c.id}
              onClick={() => setCurrentConv(c.id)}
              className={cn(
                "group flex cursor-pointer items-center gap-1 rounded-md px-3 py-2 text-sm",
                currentConv === c.id ? "bg-accent text-accent-foreground" : "hover:bg-muted"
              )}
            >
              <span className="flex-1 truncate">{c.title}</span>
              <span className="hidden shrink-0 gap-0.5 group-hover:flex">
                <Pencil
                  className="h-3.5 w-3.5 text-muted-foreground hover:text-primary"
                  onClick={(e) => { e.stopPropagation(); renameConv(c.id, c.title); }}
                />
                <Trash2
                  className="h-3.5 w-3.5 text-muted-foreground hover:text-destructive"
                  onClick={(e) => { e.stopPropagation(); removeConv(c.id); }}
                />
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* 右侧：消息区 */}
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 border-b bg-card px-6 py-3">
          <ShieldCheck className="h-4 w-4 text-primary" />
          <span className="text-sm font-medium">{currentExpert?.name || "防火墙安全专家"}</span>
          <span className="text-xs text-muted-foreground">
            查询标准 · 读取防火墙 · 只分析不修改
          </span>
        </div>

        <div ref={scrollRef} className="flex-1 overflow-y-auto px-6 py-4">
          {messages.length === 0 && !stream && <Welcome onAsk={send} />}
          {messages.map((m) =>
            m.role === "user" ? (
              <div key={m.id} className="mb-4 flex justify-end">
                <div className="max-w-[75%] whitespace-pre-wrap rounded-lg rounded-br-sm bg-primary px-4 py-2.5 text-sm text-primary-foreground">
                  {m.content}
                </div>
              </div>
            ) : (
              <AssistantMessage key={m.id} message={m} toolsOpen={toolsOpen} onToggle={() => setToolsOpen((v) => !v)} />
            )
          )}
          {stream && (
            <AssistantMessage
              message={{
                id: "streaming", role: "assistant", content: stream.content,
                tool_events: stream.toolEvents, citations: stream.citations, created_at: "",
              }}
              streaming
              startedAt={stream.startedAt}
              toolsOpen={toolsOpen}
              onToggle={() => setToolsOpen((v) => !v)}
            />
          )}
        </div>

        {/* 底部输入区 */}
        <div className="border-t bg-card px-6 py-4">
          <div className="mx-auto flex max-w-3xl items-center gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  send();
                }
              }}
              rows={1}
              aria-label="向防火墙安全专家提问"
              placeholder="例如：当前防火墙有没有公网开放 SSH？（Enter 发送，Shift+Enter 换行）"
              className="h-11 max-h-32 min-h-11 flex-1 resize-none rounded-md border border-input bg-background px-3.5 py-[11px] text-sm leading-5 outline-none transition-shadow focus:ring-2 focus:ring-ring"
            />
            <Button
              size="icon"
              aria-label={stream?.running ? "正在生成回答" : "发送消息"}
              className="h-11 w-11 shrink-0 self-center"
              disabled={!input.trim() || !!stream?.running}
              onClick={() => send()}
            >
              {stream?.running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            </Button>
          </div>
          <div className="mx-auto mt-2 max-w-3xl text-center text-[11px] text-muted-foreground">
            AI 回答基于标准知识库与防火墙只读数据；证据不足时将明确说明，不会强行判定。
          </div>
        </div>
      </div>
    </div>
  );
}

function Welcome({ onAsk }: { onAsk: (q: string) => void }) {
  const samples = [
    "当前防火墙有没有公网开放 SSH？",
    "检查一下 3306 端口的合规情况",
    "防火墙管理端口有哪些限制？依据什么标准？",
  ];
  return (
    <div className="mx-auto mt-16 max-w-xl text-center">
      <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10">
        <ShieldCheck className="h-7 w-7 text-primary" />
      </div>
      <h2 className="text-lg font-semibold">防火墙安全专家</h2>
      <p className="mt-2 text-sm text-muted-foreground">
        我可以查询安全标准（PandaWiki）与当前防火墙配置（只读），给出合规分析与整改建议。
      </p>
      <div className="mt-6 space-y-2">
        {samples.map((s) => (
          <button
            key={s}
            onClick={() => onAsk(s)}
            className="w-full rounded-md border bg-card px-4 py-2.5 text-sm hover:border-primary/40 hover:bg-accent"
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  );
}

function MarkdownContent({ content }: { content: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm, remarkBreaks]}
      components={{
        // 外链在新窗口打开，避免离开当前审计会话
        a: ({ children, ...props }) => (
          <a {...props} target="_blank" rel="noreferrer noopener">
            {children}
          </a>
        ),
        // 流式生成不完整代码围栏时仍保持可读
        pre: ({ children }) => <pre className="overflow-x-auto">{children}</pre>,
      }}
    >
      {content}
    </ReactMarkdown>
  );
}

function AnalysisLoader({
  startedAt,
  toolCount,
  toolsDone,
}: {
  startedAt?: number;
  toolCount: number;
  toolsDone: number;
}) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const update = () => setElapsed(Math.max(0, Math.floor((Date.now() - (startedAt || Date.now())) / 1000)));
    update();
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [startedAt]);

  const stage =
    toolCount === 0
      ? "准备安全分析"
      : toolsDone < toolCount
        ? "正在读取只读证据"
        : "证据已就绪，正在组织回答";

  return (
    <div className="analysis-loader" role="status" aria-live="polite">
      <div className="analysis-loader__icon" aria-hidden="true">
        <ShieldCheck className="h-4 w-4" />
        <span className="analysis-loader__pulse" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 font-medium text-foreground">
          <span>{stage}</span>
          <span className="analysis-loader__dots" aria-hidden="true">
            <i /> <i /> <i />
          </span>
        </div>
        <div className="mt-1 text-xs text-muted-foreground">
          {toolCount > 0 ? `已完成 ${toolsDone}/${toolCount} 项证据查询` : "即将查询标准与防火墙配置"}
          <span className="mx-1.5">·</span>
          已用时 {elapsed} 秒
        </div>
      </div>
    </div>
  );
}

function AssistantMessage({
  message, streaming = false, startedAt, toolsOpen, onToggle,
}: {
  message: ChatMessage;
  streaming?: boolean;
  startedAt?: number;
  toolsOpen: boolean;
  onToggle: () => void;
}) {
  const tools = message.tool_events || [];
  const citations = message.citations || [];
  return (
    <div className="mb-5 max-w-[85%]">
      {/* Tool Activity（可折叠） */}
      {tools.length > 0 && (
        <div className="mb-2 rounded-md border bg-muted/40">
          <button
            onClick={onToggle}
            className="flex w-full items-center gap-2 px-3 py-2 text-xs font-medium text-muted-foreground"
          >
            {toolsOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            工具调用过程（{tools.length}）
            {streaming && tools.some((t) => t.status === "running") && (
              <Loader2 className="h-3 w-3 animate-spin" />
            )}
          </button>
          {toolsOpen && (
            <div className="space-y-1.5 border-t px-3 py-2">
              {tools.map((t, i) => {
                const isKB = t.tool.includes("standards") || t.tool.includes("pandawiki");
                return (
                  <div key={i} className="flex items-start gap-2 rounded px-1 py-0.5 text-xs">
                    <div className="relative mt-0.5 h-4 w-4 shrink-0">
                      {t.status === "running" ? (
                        <Loader2 className="h-4 w-4 animate-spin text-primary motion-reduce:animate-none" />
                      ) : (
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        {isKB ? (
                          <BookOpen className="h-3.5 w-3.5 shrink-0 text-primary" />
                        ) : (
                          <Server className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                        )}
                        <span className="font-medium text-foreground">{t.display}</span>
                        <span className={cn(
                          "ml-auto text-[10px]",
                          t.status === "running" ? "text-primary" : "text-emerald-700"
                        )}>
                          {t.status === "running" ? "进行中" : "已完成"}
                        </span>
                      </div>
                      {t.result_brief && (
                        <div className="mt-1 text-muted-foreground">{t.result_brief}</div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* 回答内容 + 标准引用 */}
      <div className="msg-content rounded-lg rounded-bl-sm border bg-card px-4 py-3 text-sm leading-relaxed">
        {message.content ? (
          <MarkdownContent content={message.content} />
        ) : streaming ? (
          <AnalysisLoader
            startedAt={startedAt}
            toolCount={tools.length}
            toolsDone={tools.filter((t) => t.status === "done").length}
          />
        ) : (
          ""
        )}

        {citations.length > 0 && (
          <div className="mt-3 border-t pt-2">
            <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
              <BookOpen className="h-3.5 w-3.5" /> 标准依据
            </div>
            <div className="space-y-1.5">
              {citations.slice(0, 5).map((c, i) => (
                <div key={i} className="rounded border-l-2 border-primary/50 bg-accent/50 px-2.5 py-1.5 text-xs">
                  <span className="font-medium">《{c.standard_name}》</span>
                  <span className="mx-1 text-muted-foreground">第 {c.clause_id} 条</span>
                  <div className="mt-0.5 text-muted-foreground">{c.content}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
