"use client";

// 基线管理：历史冻结档案主从视图 + 历史标准重扫 + 当前配置 Diff
import { useCallback, useEffect, useState } from "react";
import {
  Archive,
  ArrowRight,
  BookOpenCheck,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  DatabaseBackup,
  FileDown,
  FileText,
  Fingerprint,
  GitCompare,
  History,
  Info,
  Layers3,
  Loader2,
  LockKeyhole,
  RefreshCw,
  Server,
  ShieldCheck,
  ShieldQuestion,
  ShieldX,
  Snowflake,
} from "lucide-react";
import { api, type Baseline, type ConfigDiff, type ScanResult } from "@/lib/api";
import { Badge, Button, Card } from "@/components/ui";
import { StatusBadge } from "@/components/status-badge";
import { cn } from "@/lib/utils";

export default function BaselinesPage() {
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Baseline | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [rescanning, setRescanning] = useState<string | null>(null);
  const [rescanResult, setRescanResult] = useState<ScanResult | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const rows = await api.baselines();
      setBaselines(rows);
      setSelectedId((current) => current || rows[0]?.id || null);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    setDetailLoading(true);
    setRescanResult(null);
    fetch(`/bff/baselines/${selectedId}`)
      .then(async (response) => {
        if (!response.ok) throw new Error(`获取基线详情失败：${response.status}`);
        return response.json();
      })
      .then(setDetail)
      .catch((e) => setError(String(e)))
      .finally(() => setDetailLoading(false));
  }, [selectedId]);

  const rescan = async (id: string) => {
    setRescanning(id);
    setError("");
    try {
      setRescanResult(await api.rescanBaseline(id));
    } catch (e) {
      setError(String(e));
    } finally {
      setRescanning(null);
    }
  };

  const createBaseline = async () => {
    const [directories, firewalls] = await Promise.all([api.directories(), api.firewalls()]);
    const created = await api.createBaseline({
      directory: directories[0]?.directory || "网络安全/防火墙",
      firewall_id: firewalls[0]?.firewall_id || "FW-PROD-001",
    });
    await load();
    setSelectedId(created.id);
  };

  return (
    <div className="h-full overflow-y-auto bg-slate-50/70 p-6">
      <div className="mx-auto max-w-7xl space-y-5">
        <PageIntro count={baselines.length} onCreate={createBaseline} />

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
        )}

        {loading ? (
          <Card className="flex items-center gap-3 p-8 text-sm text-muted-foreground">
            <Loader2 className="h-5 w-5 animate-spin" /> 正在加载历史基线……
          </Card>
        ) : baselines.length === 0 ? (
          <EmptyState onCreate={createBaseline} />
        ) : (
          <div className="grid min-h-[650px] gap-4 xl:grid-cols-[360px_minmax(0,1fr)]">
            <BaselineList
              baselines={baselines}
              selectedId={selectedId}
              onSelect={setSelectedId}
            />
            <div className="min-w-0 space-y-4">
              {detailLoading || !detail ? (
                <DetailSkeleton />
              ) : (
                <BaselineDetail
                  baseline={detail}
                  rescanning={rescanning === detail.id}
                  onRescan={() => rescan(detail.id)}
                />
              )}
              {rescanResult && <RescanResult result={rescanResult} />}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function PageIntro({ count, onCreate }: { count: number; onCreate: () => void }) {
  return (
    <div className="overflow-hidden rounded-xl border border-blue-200 bg-gradient-to-r from-blue-950 to-slate-800 text-white shadow-sm">
      <div className="flex flex-col gap-4 p-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-white/10">
            <DatabaseBackup className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-semibold">基线管理</h1>
              <Badge className="bg-white/15 text-white">{count} 份历史档案</Badge>
            </div>
            <p className="mt-1 max-w-3xl text-sm leading-relaxed text-blue-100">
              基线是某次检查时冻结的标准与防火墙配置。选择历史档案后，可查看当时依据、确认相对变化，并使用当时标准重新检查当前配置。
            </p>
          </div>
        </div>
        <Button className="shrink-0 bg-white text-blue-950 hover:bg-blue-50" onClick={onCreate}>
          <Snowflake className="h-4 w-4" /> 手动冻结当前状态
        </Button>
      </div>
      <div className="grid border-t border-white/10 bg-black/10 sm:grid-cols-3">
        <IntroStep icon={<LockKeyhole />} title="冻结" text="历史内容不随当前数据变化" />
        <IntroStep icon={<GitCompare />} title="比较" text="识别新增、删除和修改规则" />
        <IntroStep icon={<History />} title="重扫" text="按历史标准检查当前配置" />
      </div>
    </div>
  );
}

function IntroStep({ icon, title, text }: { icon: React.ReactNode; title: string; text: string }) {
  return (
    <div className="flex items-center gap-2.5 border-b border-white/10 px-4 py-3 last:border-b-0 sm:border-b-0 sm:border-r sm:last:border-r-0 [&_svg]:h-4 [&_svg]:w-4 [&_svg]:text-blue-200">
      {icon}
      <div>
        <div className="text-xs font-semibold">{title}</div>
        <div className="mt-0.5 text-[11px] text-blue-100/75">{text}</div>
      </div>
    </div>
  );
}

function BaselineList({
  baselines,
  selectedId,
  onSelect,
}: {
  baselines: Baseline[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <Card className="overflow-hidden border-slate-200">
      <div className="border-b bg-slate-50/80 px-4 py-3">
        <div className="text-sm font-semibold">历史基线</div>
        <div className="mt-0.5 text-xs text-muted-foreground">按创建时间倒序排列，点击查看冻结详情。</div>
      </div>
      <div className="max-h-[720px] divide-y overflow-y-auto">
        {baselines.map((baseline, index) => {
          const selected = selectedId === baseline.id;
          const changeCount = getChangeCount(baseline.previous_diff);
          return (
            <button
              key={baseline.id}
              type="button"
              onClick={() => onSelect(baseline.id)}
              className={cn(
                "relative w-full cursor-pointer px-4 py-3 text-left transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
                selected ? "bg-blue-50" : "bg-white hover:bg-slate-50"
              )}
            >
              {selected && <span className="absolute inset-y-0 left-0 w-1 bg-primary" />}
              <div className="flex items-start gap-3">
                <div className={cn(
                  "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg",
                  selected ? "bg-primary text-white" : "bg-slate-100 text-slate-600"
                )}>
                  <Archive className="h-4 w-4" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-semibold">{baseline.firewall_name}</span>
                    {index === 0 && <Badge variant="default">最新</Badge>}
                  </div>
                  <div className="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground">
                    <CalendarClock className="h-3.5 w-3.5" />
                    {formatDate(baseline.created_at)}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <Badge variant="outline">{baseline.clause_count} 条标准条款</Badge>
                    <Badge variant="outline">{baseline.rule_count} 条规则</Badge>
                  </div>
                  <div className="mt-2">
                    {!baseline.previous_diff ? (
                      <span className="text-[11px] text-muted-foreground">首份历史档案</span>
                    ) : changeCount === 0 && baseline.previous_diff.same_standard_hash ? (
                      <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" /> 与上一份内容完全一致
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[11px] text-amber-700">
                        <GitCompare className="h-3.5 w-3.5" /> 相对上一份有 {changeCount} 项配置变化
                      </span>
                    )}
                  </div>
                </div>
                <ArrowRight className={cn("mt-1 h-4 w-4 shrink-0", selected ? "text-primary" : "text-slate-300")} />
              </div>
            </button>
          );
        })}
      </div>
    </Card>
  );
}

function BaselineDetail({
  baseline,
  rescanning,
  onRescan,
}: {
  baseline: Baseline;
  rescanning: boolean;
  onRescan: () => void;
}) {
  const documents = baseline.document_snapshot?.documents || [];
  const rules = baseline.firewall_snapshot?.firewall?.rules || [];
  const changeCount = getChangeCount(baseline.previous_diff);

  return (
    <Card className="overflow-hidden border-slate-200">
      <div className="border-b bg-white p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="flex min-w-0 items-start gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <Snowflake className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold">{baseline.display_name}</h2>
                <Badge variant="outline">不可变快照</Badge>
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                审计编号 {baseline.id.slice(0, 8).toUpperCase()} · 创建于 {formatDate(baseline.created_at)}
              </div>
            </div>
          </div>
          <Button onClick={onRescan} disabled={rescanning}>
            {rescanning ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
            {rescanning ? "正在读取当前配置" : "按此基线重扫当前配置"}
          </Button>
        </div>
      </div>

      <div className="space-y-5 p-5">
        <SnapshotComparison baseline={baseline} changeCount={changeCount} />

        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <MetricCard icon={<BookOpenCheck />} label="冻结标准" value={baseline.document_version_label} hint={baseline.standard_source_label} />
          <MetricCard icon={<FileText />} label="标准内容" value={`${baseline.document_count} 份文档`} hint={`${baseline.clause_count} 条具体条款`} />
          <MetricCard icon={<Server />} label="冻结设备" value={baseline.firewall_name} hint={`${baseline.rule_count} 条规则 · ${baseline.firewall_version || "版本未记录"}`} />
          <MetricCard icon={<Fingerprint />} label="完整性指纹" value={baseline.hash_short} hint="标准与配置内容哈希" mono />
        </div>

        {baseline.latest_scan && (
          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <ClipboardCheck className="h-4 w-4 text-primary" /> 创建时扫描结论
              </div>
              <span className="text-xs text-muted-foreground">{formatDate(baseline.latest_scan.created_at)}</span>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
              <MiniStat label="总检查项" value={baseline.latest_scan.summary.total} />
              <MiniStat label="合规" value={baseline.latest_scan.summary.compliant} tone="green" />
              <MiniStat label="不合规" value={baseline.latest_scan.summary.non_compliant} tone="red" />
              <MiniStat label="证据不足" value={baseline.latest_scan.summary.insufficient} tone="amber" />
            </div>
          </div>
        )}

        <section>
          <SectionTitle icon={<BookOpenCheck />} title="冻结的标准依据" description="以下内容是创建基线时保存的条款，不会随 PandaWiki 当前内容变化。" />
          <div className="mt-3 space-y-3">
            {documents.map((doc) => (
              <div key={doc.doc_id} className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold">《{doc.name}》</div>
                  <Badge variant="outline">{doc.clauses?.length || 0} 条</Badge>
                </div>
                <div className="mt-1 text-xs text-muted-foreground">{formatChapter(doc.chapter)}</div>
                <div className="mt-3 divide-y rounded-lg border bg-slate-50/60">
                  {(doc.clauses || []).map((clause) => (
                    <div key={clause.clause_id} className="grid gap-1 px-3 py-2.5 text-xs sm:grid-cols-[90px_1fr]">
                      <span className="font-semibold text-primary">第 {clause.clause_id} 条</span>
                      <span className="leading-relaxed text-slate-700">{clause.content}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section>
          <SectionTitle icon={<Layers3 />} title="冻结的防火墙规则" description={`基线保存了当时的 ${rules.length} 条规则；展开用于审计追溯。`} />
          <details className="mt-3 overflow-hidden rounded-lg border border-slate-200 bg-white">
            <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-medium hover:bg-slate-50">
              查看 {rules.length} 条冻结规则
              <ArrowRight className="h-4 w-4 text-muted-foreground" />
            </summary>
            <div className="overflow-x-auto border-t">
              <table className="w-full min-w-[720px] text-left text-xs">
                <thead className="bg-slate-50 text-muted-foreground">
                  <tr><th className="px-3 py-2">规则</th><th>来源</th><th>目标</th><th>协议/端口</th><th>动作</th><th>说明</th></tr>
                </thead>
                <tbody className="divide-y">
                  {rules.map((rule) => (
                    <tr key={rule.id}>
                      <td className="px-3 py-2 font-mono">{rule.id}</td>
                      <td>{rule.source ?? "（未记录）"}</td>
                      <td>{rule.destination}</td>
                      <td>{rule.protocol}/{rule.port}</td>
                      <td>{rule.action}</td>
                      <td className="pr-3">{rule.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>

        <div className="flex items-center gap-2 border-t pt-4 text-[11px] text-muted-foreground">
          <LockKeyhole className="h-3.5 w-3.5" />
          完整 SHA-256：<span className="break-all font-mono">{baseline.hash}</span>
        </div>
      </div>
    </Card>
  );
}

function SnapshotComparison({ baseline, changeCount }: { baseline: Baseline; changeCount: number }) {
  if (!baseline.previous_diff) {
    return (
      <div className="flex items-start gap-3 rounded-lg border border-blue-200 bg-blue-50 p-4">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-blue-700" />
        <div>
          <div className="text-sm font-semibold text-blue-950">这是首份历史基线</div>
          <div className="mt-1 text-xs text-blue-800">没有更早的档案可供比较，它将作为后续变化追踪的起点。</div>
        </div>
      </div>
    );
  }
  if (changeCount === 0 && baseline.previous_diff.same_standard_hash) {
    return (
      <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4">
        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700" />
        <div>
          <div className="text-sm font-semibold text-emerald-950">与上一份基线内容完全一致</div>
          <div className="mt-1 text-xs text-emerald-800">
            标准快照与 {baseline.rule_count} 条防火墙规则均未变化。你之前看到的多份详情相同，是因为这些扫描确实冻结了同一份内容。
          </div>
        </div>
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 p-4">
      <div className="flex items-center gap-2 text-sm font-semibold text-amber-950">
        <GitCompare className="h-4 w-4" /> 与上一份基线相比发生变化
      </div>
      <div className="mt-2 flex flex-wrap gap-2 text-xs">
        <Badge variant="success">新增 {baseline.previous_diff.summary.added}</Badge>
        <Badge variant="destructive">删除 {baseline.previous_diff.summary.removed}</Badge>
        <Badge variant="warning">修改 {baseline.previous_diff.summary.modified}</Badge>
        <Badge variant="outline">标准{baseline.previous_diff.same_standard_hash ? "未变化" : "已变化"}</Badge>
      </div>
    </div>
  );
}

function MetricCard({ icon, label, value, hint, mono }: { icon: React.ReactNode; label: string; value: string; hint: string; mono?: boolean }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex items-center gap-1.5 text-xs text-muted-foreground [&_svg]:h-3.5 [&_svg]:w-3.5 [&_svg]:text-primary">{icon}{label}</div>
      <div className={cn("mt-2 truncate text-sm font-semibold", mono && "font-mono")}>{value}</div>
      <div className="mt-1 text-[11px] text-muted-foreground">{hint}</div>
    </div>
  );
}

function SectionTitle({ icon, title, description }: { icon: React.ReactNode; title: string; description: string }) {
  return (
    <div className="flex items-start gap-2 [&_svg]:mt-0.5 [&_svg]:h-4 [&_svg]:w-4 [&_svg]:text-primary">
      {icon}
      <div><div className="text-sm font-semibold">{title}</div><div className="mt-0.5 text-xs text-muted-foreground">{description}</div></div>
    </div>
  );
}

function MiniStat({ label, value, tone }: { label: string; value: number; tone?: "green" | "red" | "amber" }) {
  return (
    <div className={cn("rounded-md border bg-white px-2 py-2", tone === "green" && "text-green-700", tone === "red" && "text-red-700", tone === "amber" && "text-amber-700")}>
      <div className="text-lg font-bold">{value}</div><div className="text-[11px] text-muted-foreground">{label}</div>
    </div>
  );
}

function RescanResult({ result }: { result: ScanResult }) {
  const diff = result.config_diff;
  return (
    <Card className="border-primary/25 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-sm font-semibold"><RefreshCw className="h-4 w-4 text-primary" />历史标准重扫结果</div>
          <div className="mt-1 text-xs text-muted-foreground">使用此基线冻结的标准检查当前防火墙，并对比当时配置。</div>
        </div>
        {result.report_id && <a href={api.reportDownloadUrl(result.report_id)} download><Button size="sm"><FileDown className="h-3.5 w-3.5" /> 下载重扫报告</Button></a>}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
        <MiniStat label="总检查项" value={result.summary.total} />
        <MiniStat label="合规" value={result.summary.compliant} tone="green" />
        <MiniStat label="不合规" value={result.summary.non_compliant} tone="red" />
        <MiniStat label="证据不足" value={result.summary.insufficient} tone="amber" />
      </div>
      {diff && <DiffSummary diff={diff} />}
      <div className="mt-4 divide-y rounded-lg border">
        {result.items.map((item) => (
          <div key={item.check_key} className="flex items-center gap-3 px-3 py-2.5 text-sm">
            {item.status === "COMPLIANT" ? <ShieldCheck className="h-4 w-4 text-green-600" /> : item.status === "NON_COMPLIANT" ? <ShieldX className="h-4 w-4 text-red-600" /> : <ShieldQuestion className="h-4 w-4 text-amber-600" />}
            <span className="flex-1">{item.name}</span><StatusBadge status={item.status} />
          </div>
        ))}
      </div>
    </Card>
  );
}

function DiffSummary({ diff }: { diff: ConfigDiff }) {
  const count = getChangeCount(diff);
  return (
    <div className={cn("mt-4 rounded-lg border p-3 text-sm", count ? "border-amber-200 bg-amber-50" : "border-emerald-200 bg-emerald-50")}>
      <div className="flex items-center gap-2 font-medium"><GitCompare className="h-4 w-4" />{count ? "当前配置相对基线有变化" : "当前配置与基线一致"}</div>
      <div className="mt-1 text-xs text-muted-foreground">新增 {diff.summary.added} · 删除 {diff.summary.removed} · 修改 {diff.summary.modified}</div>
    </div>
  );
}

function DetailSkeleton() {
  return <Card className="h-[650px] animate-pulse border-slate-200 bg-slate-100" />;
}

function EmptyState({ onCreate }: { onCreate: () => void }) {
  return (
    <Card className="p-10 text-center">
      <Archive className="mx-auto h-10 w-10 text-slate-300" />
      <div className="mt-3 font-semibold">还没有历史基线</div>
      <div className="mt-1 text-sm text-muted-foreground">完成一次合规扫描会自动保存，或者现在手动冻结当前状态。</div>
      <Button className="mt-4" onClick={onCreate}><Snowflake className="h-4 w-4" /> 创建首份基线</Button>
    </Card>
  );
}

function getChangeCount(diff?: ConfigDiff) {
  if (!diff) return 0;
  return diff.summary.added + diff.summary.removed + diff.summary.modified;
}

function formatDate(value: string) {
  const normalized = /Z$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`;
  return new Date(normalized).toLocaleString("zh-CN", { hour12: false });
}

function formatChapter(value?: string) {
  if (!value || value === "未分类") return "标准正文（原文未设置章节目录）";
  return value;
}
