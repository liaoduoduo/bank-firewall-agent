"use client";

// 基线管理：列表 + 查看 + 重新扫描 + 下载报告（重扫结果含 Diff）
import { useCallback, useEffect, useState } from "react";
import {
  DatabaseBackup, Loader2, RefreshCw, Eye, FileDown, GitCompare,
  ShieldCheck, ShieldX, ShieldQuestion, ArrowLeft, Snowflake,
} from "lucide-react";
import { api, type Baseline, type ScanResult } from "@/lib/api";
import { Button, Card, Badge } from "@/components/ui";
import { StatusBadge } from "@/components/status-badge";

export default function BaselinesPage() {
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [loading, setLoading] = useState(true);
  const [rescanning, setRescanning] = useState<string | null>(null);
  const [rescanResult, setRescanResult] = useState<ScanResult | null>(null);
  const [detail, setDetail] = useState<Baseline | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setBaselines(await api.baselines());
    } catch { /* 静默 */ } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const rescan = async (id: string) => {
    setRescanning(id);
    try {
      setRescanResult(await api.rescanBaseline(id));
    } finally {
      setRescanning(null);
    }
  };

  const openDetail = async (id: string) => {
    try {
      const r = await fetch(`${process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000"}/api/baselines/${id}`);
      setDetail(await r.json());
    } catch { /* 静默 */ }
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="flex items-center gap-2">
          <DatabaseBackup className="h-5 w-5 text-primary" />
          <h1 className="text-lg font-semibold">基线管理</h1>
          <span className="text-xs text-muted-foreground">
            基线 = 标准快照 + 防火墙配置快照（创建后冻结，不随当前数据变化）
          </span>
        </div>

        {loading ? (
          <Card className="flex items-center gap-3 p-8 text-sm text-muted-foreground">
            <Loader2 className="h-5 w-5 animate-spin" /> 加载中……
          </Card>
        ) : baselines.length === 0 ? (
          <Card className="p-8 text-center text-sm text-muted-foreground">
            暂无基线。请前往「合规扫描」执行一次扫描（自动创建基线），或点击下方按钮手动创建。
            <div className="mt-4">
              <Button
                onClick={async () => {
                  const dirs = await api.directories();
                  const fws = await api.firewalls();
                  await api.createBaseline({
                    directory: dirs[0]?.directory || "网络安全/防火墙",
                    firewall_id: fws[0]?.firewall_id || "FW-PROD-001",
                  });
                  load();
                }}
              >
                创建基线
              </Button>
            </div>
          </Card>
        ) : (
          <Card className="divide-y">
            {baselines.map((b) => (
              <div key={b.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <Snowflake className="h-4 w-4 shrink-0 text-sky-500" />
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium">{b.name}</div>
                  <div className="text-xs text-muted-foreground">
                    {b.document_directory} · {b.document_version} · {b.firewall_name}（{b.rule_count} 条规则）·{" "}
                    {new Date(b.created_at.replace(" ", "T") + "Z").toLocaleString("zh-CN", { hour12: false })}
                  </div>
                  <div className="font-mono text-[10px] text-muted-foreground">hash: {b.hash.slice(0, 24)}…</div>
                </div>
                <div className="flex shrink-0 gap-2">
                  <Button variant="outline" size="sm" onClick={() => openDetail(b.id)}>
                    <Eye className="h-3.5 w-3.5" /> 查看
                  </Button>
                  <Button size="sm" onClick={() => rescan(b.id)} disabled={rescanning === b.id}>
                    {rescanning === b.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <RefreshCw className="h-3.5 w-3.5" />
                    )}
                    重新扫描
                  </Button>
                </div>
              </div>
            ))}
          </Card>
        )}

        {/* 重扫结果 */}
        {rescanResult && (
          <Card className="p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-medium">
                <RefreshCw className="h-4 w-4 text-primary" />
                重新扫描结果
                <span className="text-xs font-normal text-muted-foreground">
                  基线冻结标准 {rescanResult.document_version} + 当前防火墙配置
                </span>
              </div>
              <div className="flex gap-2">
                {rescanResult.report_id && (
                  <a href={api.reportDownloadUrl(rescanResult.report_id)} download>
                    <Button size="sm"><FileDown className="h-3.5 w-3.5" /> 下载报告</Button>
                  </a>
                )}
              </div>
            </div>
            <div className="grid grid-cols-4 gap-3 text-center">
              <Stat label="总检查项" value={rescanResult.summary.total} />
              <Stat label="合规" value={rescanResult.summary.compliant} tone="text-green-700 bg-green-50" />
              <Stat label="不合规" value={rescanResult.summary.non_compliant} tone="text-red-700 bg-red-50" />
              <Stat label="证据不足" value={rescanResult.summary.insufficient} tone="text-amber-700 bg-amber-50" />
            </div>

            {rescanResult.config_diff && (
              <div className="mt-4">
                <div className="mb-2 flex items-center gap-2 text-sm font-medium">
                  <GitCompare className="h-4 w-4 text-primary" /> 配置变化
                </div>
                <div className="space-y-1.5 text-sm">
                  {rescanResult.config_diff.added.map((r) => (
                    <div key={r.id} className="flex items-center gap-2 rounded border px-3 py-1.5 text-xs">
                      <Badge variant="success">新增</Badge>
                      <span className="font-mono">{r.id}</span>
                      <span className="text-muted-foreground">
                        {r.source ?? "（无来源）"} → {r.destination}:{r.port} {r.action}
                      </span>
                    </div>
                  ))}
                  {rescanResult.config_diff.removed.map((r) => (
                    <div key={r.id} className="flex items-center gap-2 rounded border px-3 py-1.5 text-xs">
                      <Badge variant="destructive">删除</Badge>
                      <span className="font-mono">{r.id}</span>
                      <span className="text-muted-foreground">
                        {r.source ?? "（无来源）"} → {r.destination}:{r.port} {r.action}
                      </span>
                    </div>
                  ))}
                  {rescanResult.config_diff.modified.map((m) => (
                    <div key={m.rule_id} className="rounded border px-3 py-1.5 text-xs">
                      <div className="flex items-center gap-2">
                        <Badge variant="warning">已修改</Badge>
                        <span className="font-mono">{m.rule_id}</span>
                      </div>
                      {m.changes.map((c) => (
                        <div key={c.field} className="mt-1 flex items-center gap-2">
                          <span className="w-20 text-muted-foreground">{c.field}</span>
                          <span className="rounded bg-red-50 px-1.5 py-0.5 font-mono text-red-700 line-through">
                            {String(c.old ?? "（空）")}
                          </span>
                          <span>→</span>
                          <span className="rounded bg-green-50 px-1.5 py-0.5 font-mono text-green-700">
                            {String(c.new ?? "（空）")}
                          </span>
                        </div>
                      ))}
                    </div>
                  ))}
                  {rescanResult.config_diff.summary.added +
                    rescanResult.config_diff.summary.removed +
                    rescanResult.config_diff.summary.modified === 0 && (
                    <div className="text-xs text-muted-foreground">防火墙配置相对基线无变化</div>
                  )}
                </div>
              </div>
            )}

            <div className="mt-4 divide-y rounded-md border">
              {rescanResult.items.map((item) => (
                <div key={item.check_key} className="flex items-center gap-3 px-3 py-2 text-sm">
                  {item.status === "COMPLIANT" ? (
                    <ShieldCheck className="h-4 w-4 text-green-600" />
                  ) : item.status === "NON_COMPLIANT" ? (
                    <ShieldX className="h-4 w-4 text-red-600" />
                  ) : (
                    <ShieldQuestion className="h-4 w-4 text-amber-600" />
                  )}
                  <span className="flex-1">{item.name}</span>
                  <StatusBadge status={item.status} />
                </div>
              ))}
            </div>
          </Card>
        )}

        {/* 基线详情 */}
        {detail && (
          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="font-semibold">{detail.name}</h3>
              <Button variant="ghost" size="sm" onClick={() => setDetail(null)}>
                <ArrowLeft className="h-3.5 w-3.5" /> 返回
              </Button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <Info label="标准目录" value={detail.document_directory} />
              <Info label="标准版本（冻结）" value={detail.document_version} />
              <Info label="防火墙" value={`${detail.firewall_name}（${detail.rule_count} 条规则）`} />
              <Info label="hash" value={detail.hash} mono />
            </div>
            {detail.document_snapshot?.documents?.map((doc) => (
              <div key={doc.doc_id} className="mt-3 rounded-md border p-3 text-xs">
                <div className="font-medium">《{doc.name}》{doc.chapter}</div>
                {doc.clauses?.map((c) => (
                  <div key={c.clause_id} className="mt-1.5 text-muted-foreground">
                    <span className="font-medium text-foreground">第 {c.clause_id} 条</span> {c.content}
                  </div>
                ))}
              </div>
            ))}
          </Card>
        )}
      </div>
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className={`rounded-md border p-3 ${tone || ""}`}>
      <div className="text-2xl font-bold">{value}</div>
      <div className="text-xs text-muted-foreground">{label}</div>
    </div>
  );
}

function Info({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="rounded border px-2.5 py-1.5">
      <span className="text-muted-foreground">{label}：</span>
      <span className={mono ? "font-mono text-[10px]" : ""}>{value}</span>
    </div>
  );
}
