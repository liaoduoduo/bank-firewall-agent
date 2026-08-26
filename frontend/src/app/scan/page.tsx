"use client";

// 合规扫描：选择标准目录 + 防火墙 → 扫描 → 三态结果 + 检查项详情 + Diff + PDF
import { useEffect, useState } from "react";
import {
  ScanSearch, Loader2, FileDown, RefreshCw, ArrowLeft, GitCompare,
} from "lucide-react";
import {
  api, type ConfigDiff, type Directory, type Firewall,
  type RuleDiff, type ScanItem, type ScanResult,
} from "@/lib/api";
import { Button, Card, Badge } from "@/components/ui";
import { cn } from "@/lib/utils";
import { StatusBadge, StatusIcon } from "@/components/status-badge";

export default function ScanPage() {
  const [dirs, setDirs] = useState<Directory[]>([]);
  const [fws, setFws] = useState<Firewall[]>([]);
  const [dir, setDir] = useState("");
  const [fw, setFw] = useState("");
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [detail, setDetail] = useState<ScanItem | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.directories().then((d) => { setDirs(d); if (d[0]) setDir(d[0].directory); }).catch(() => {});
    api.firewalls().then((f) => { setFws(f); if (f[0]) setFw(f[0].firewall_id); }).catch(() => {});
  }, []);

  const startScan = async (baselineId?: string) => {
    setScanning(true);
    setError("");
    setDetail(null);
    try {
      const r = baselineId
        ? await api.rescanBaseline(baselineId)
        : await api.scan({ directory: dir, firewall_id: fw });
      setResult(r);
    } catch (e) {
      setError(String(e));
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="flex items-center gap-2">
          <ScanSearch className="h-5 w-5 text-primary" />
          <h1 className="text-lg font-semibold">合规扫描</h1>
        </div>

        {/* 扫描配置 */}
        <Card className="p-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-muted-foreground">标准目录</label>
              <select
                value={dir}
                onChange={(e) => setDir(e.target.value)}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              >
                {dirs.map((d) => (
                  <option key={d.directory} value={d.directory}>
                    {d.directory}（{d.document_count} 份文档 / {d.clause_count} 条条款）
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-muted-foreground">防火墙</label>
              <select
                value={fw}
                onChange={(e) => setFw(e.target.value)}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              >
                {fws.map((f) => (
                  <option key={f.firewall_id} value={f.firewall_id}>
                    {f.name}（{f.rule_count} 条规则）
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="mt-4 flex items-center gap-3">
            <Button onClick={() => startScan()} disabled={scanning || !dir || !fw}>
              {scanning ? <Loader2 className="h-4 w-4 animate-spin" /> : <ScanSearch className="h-4 w-4" />}
              开始扫描
            </Button>
            <span className="text-xs text-muted-foreground">
              扫描将自动创建基线（冻结标准快照与防火墙配置快照）
            </span>
          </div>
          {error && <div className="mt-3 rounded bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</div>}
        </Card>

        {scanning && !result && (
          <Card className="flex items-center gap-3 p-8 text-sm text-muted-foreground">
            <Loader2 className="h-5 w-5 animate-spin text-primary" />
            正在获取标准 → 获取防火墙配置 → 逐项检查……
          </Card>
        )}

        {result && (
          <>
            {/* 统计 */}
            <Card className="p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm font-medium">
                  扫描结果
                  <span className="ml-2 text-xs font-normal text-muted-foreground">
                    {result.document_directory} · {result.document_version} ·{" "}
                    {result.firewall.name}（{result.firewall.rule_count} 条规则）
                    {result.baseline_name && ` · 基线：${result.baseline_name}`}
                  </span>
                </div>
                <div className="flex gap-2">
                  {result.config_diff && (
                    <Button variant="outline" size="sm" onClick={() => startScan(result.baseline_id)}>
                      <RefreshCw className="h-3.5 w-3.5" /> 重新扫描
                    </Button>
                  )}
                  {result.report_id && (
                    <a href={api.reportDownloadUrl(result.report_id)} download>
                      <Button size="sm">
                        <FileDown className="h-3.5 w-3.5" /> 下载报告
                      </Button>
                    </a>
                  )}
                </div>
              </div>
              <div className="grid grid-cols-4 gap-3 text-center">
                <StatBox label="总检查项" value={result.summary.total} />
                <StatBox label="合规" value={result.summary.compliant} tone="success" />
                <StatBox label="不合规" value={result.summary.non_compliant} tone="destructive" />
                <StatBox label="证据不足" value={result.summary.insufficient} tone="warning" />
              </div>
            </Card>

            {/* 配置 Diff */}
            {result.config_diff && (
              <DiffPanel diff={result.config_diff} />
            )}

            {/* 检查项列表 */}
            <Card className="divide-y">
              {result.items.map((item) => (
                <button
                  key={item.check_key}
                  onClick={() => setDetail(item)}
                  className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-accent/50"
                >
                  <StatusIcon status={item.status} />
                  <span className="flex-1 text-sm font-medium">{item.name}</span>
                  <span className="text-xs text-muted-foreground">
                    《{item.standard_name}》第 {item.clause_id} 条
                  </span>
                  <StatusBadge status={item.status} />
                </button>
              ))}
            </Card>
          </>
        )}

        {/* 检查项详情 */}
        {detail && (
          <ItemDetail item={detail} onClose={() => setDetail(null)} />
        )}
      </div>
    </div>
  );
}

function StatBox({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className={cn("rounded-md border p-3", tone === "success" && "bg-green-50", tone === "destructive" && "bg-red-50", tone === "warning" && "bg-amber-50")}>
      <div className={cn(
        "text-2xl font-bold",
        tone === "success" && "text-green-700", tone === "destructive" && "text-red-700", tone === "warning" && "text-amber-700"
      )}>{value}</div>
      <div className="text-xs text-muted-foreground">{label}</div>
    </div>
  );
}

function DiffPanel({ diff }: { diff: ConfigDiff }) {
  if (!diff.summary.added && !diff.summary.removed && !diff.summary.modified) {
    return (
      <Card className="flex items-center gap-2 p-4 text-sm text-muted-foreground">
        <GitCompare className="h-4 w-4" /> 配置对比：防火墙配置相对基线无变化
      </Card>
    );
  }
  return (
    <Card className="p-4">
      <div className="mb-3 flex items-center gap-2 text-sm font-medium">
        <GitCompare className="h-4 w-4 text-primary" /> 配置变化
        <span className="text-xs font-normal text-muted-foreground">
          （相对基线：新增 {diff.summary.added} · 删除 {diff.summary.removed} · 修改 {diff.summary.modified}）
        </span>
      </div>
      <div className="space-y-2 text-sm">
        {diff.added.map((r) => (
          <RuleRow key={r.id} change="新增" rule={r} />
        ))}
        {diff.removed.map((r) => (
          <RuleRow key={r.id} change="删除" rule={r} />
        ))}
        {diff.modified.map((m) => (
          <div key={m.rule_id} className="rounded-md border px-3 py-2">
            <div className="mb-1.5 flex items-center gap-2">
              <Badge variant="warning">已修改</Badge>
              <span className="font-mono text-xs">{m.rule_id}</span>
            </div>
            <div className="space-y-1">
              {m.changes.map((c) => (
                <div key={c.field} className="flex items-center gap-2 text-xs">
                  <span className="w-20 text-muted-foreground">{c.field}</span>
                  <span className="rounded bg-red-50 px-1.5 py-0.5 font-mono text-red-700 line-through">
                    {String(c.old ?? "（空）")}
                  </span>
                  <span className="text-muted-foreground">→</span>
                  <span className="rounded bg-green-50 px-1.5 py-0.5 font-mono text-green-700">
                    {String(c.new ?? "（空）")}
                  </span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function RuleRow({ change, rule }: { change: string; rule: RuleDiff }) {
  const variant = change === "新增" ? "success" : "destructive";
  return (
    <div className="flex items-center gap-3 rounded-md border px-3 py-2">
      <Badge variant={variant}>{change}</Badge>
      <span className="font-mono text-xs">{rule.id}</span>
      <span className="flex-1 text-xs text-muted-foreground">
        {rule.source ?? "（无来源）"} → {rule.destination}:{rule.port}（{rule.protocol}）{rule.action}
      </span>
    </div>
  );
}

function ItemDetail({ item, onClose }: { item: ScanItem; reportRulesNote?: string; onClose: () => void }) {
  return (
    <Card className="p-5">
      <div className="mb-4 flex items-start justify-between">
        <div className="flex items-center gap-2">
          <StatusIcon status={item.status} />
          <h3 className="font-semibold">{item.name}</h3>
          <StatusBadge status={item.status} />
        </div>
        <Button variant="ghost" size="sm" onClick={onClose}>
          <ArrowLeft className="h-3.5 w-3.5" /> 返回
        </Button>
      </div>

      <div className="space-y-4 text-sm">
        <div>
          <div className="mb-1 text-xs font-semibold text-muted-foreground">标准依据</div>
          <div className="rounded-md border-l-2 border-primary/50 bg-accent/50 px-3 py-2">
            《{item.standard_name}》{item.chapter} · 第 {item.clause_id} 条
            <div className="mt-1 text-muted-foreground">{item.requirement}</div>
          </div>
        </div>

        <div>
          <div className="mb-1 text-xs font-semibold text-muted-foreground">
            实际配置 / 证据{item.matched_rules.length > 0 && `（涉及规则：${item.matched_rules.join(", ")}）`}
          </div>
          <div className="rounded-md border bg-muted/40 px-3 py-2 font-mono text-xs leading-relaxed">
            {item.evidence}
          </div>
        </div>

        {item.status === "INSUFFICIENT_EVIDENCE" && (
          <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
            证据不足，无法判断——系统不会在缺少证据时强行给出合规或不合规结论。
          </div>
        )}

        {item.remediation && (
          <div>
            <div className="mb-1 text-xs font-semibold text-muted-foreground">整改建议（不自动执行）</div>
            <div className="rounded-md border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
              {item.remediation}
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}
