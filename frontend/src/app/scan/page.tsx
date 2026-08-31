"use client";

// 合规扫描：选择当前标准与防火墙 → 批量检查 → 三态结果 → 自动冻结基线
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  Check,
  CheckCircle2,
  Database,
  FileDown,
  FileText,
  GitCompare,
  Info,
  Loader2,
  LockKeyhole,
  RefreshCw,
  ScanSearch,
  Server,
  Shield,
} from "lucide-react";
import {
  api,
  type ConfigDiff,
  type Directory,
  type Firewall,
  type RuleDiff,
  type ScanItem,
  type ScanResult,
} from "@/lib/api";
import { Badge, Button, Card } from "@/components/ui";
import { StatusBadge, StatusIcon } from "@/components/status-badge";
import { cn } from "@/lib/utils";

export default function ScanPage() {
  const [dirs, setDirs] = useState<Directory[]>([]);
  const [fws, setFws] = useState<Firewall[]>([]);
  const [dir, setDir] = useState("");
  const [fw, setFw] = useState("");
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [detail, setDetail] = useState<ScanItem | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.directories(), api.firewalls()])
      .then(([directories, firewalls]) => {
        setDirs(directories);
        setFws(firewalls);
        if (directories[0]) setDir(directories[0].directory);
        if (firewalls[0]) setFw(firewalls[0].firewall_id);
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoadingOptions(false));
  }, []);

  const selectedDir = dirs.find((item) => item.directory === dir);
  const selectedFw = fws.find((item) => item.firewall_id === fw);

  const startScan = async (baselineId?: string) => {
    setScanning(true);
    setError("");
    setDetail(null);
    try {
      const scanResult = baselineId
        ? await api.rescanBaseline(baselineId)
        : await api.scan({ directory: dir, firewall_id: fw });
      setResult(scanResult);
    } catch (e) {
      setError(String(e));
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto bg-slate-50/70 p-6">
      <div className="mx-auto max-w-7xl space-y-5">
        <PageIntro />

        <div className="grid gap-4 lg:grid-cols-2">
          <SelectionPanel
            step="01"
            title="选择检查标准"
            description="本次扫描将按所选标准的具体条款逐项判断。"
            icon={<BookOpenCheck className="h-5 w-5" />}
          >
            {loadingOptions ? (
              <OptionSkeleton />
            ) : dirs.length ? (
              <div className="space-y-2">
                {dirs.map((item) => (
                  <button
                    key={item.directory}
                    type="button"
                    aria-pressed={dir === item.directory}
                    onClick={() => setDir(item.directory)}
                    className={cn(
                      "group flex min-h-[92px] w-full cursor-pointer items-center gap-3 rounded-lg border bg-white p-3 text-left transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      dir === item.directory
                        ? "border-primary bg-blue-50/60 shadow-sm"
                        : "border-slate-200 hover:border-primary/40 hover:bg-slate-50"
                    )}
                  >
                    <div className={cn(
                      "flex h-11 w-11 shrink-0 items-center justify-center rounded-lg",
                      dir === item.directory ? "bg-primary text-white" : "bg-slate-100 text-slate-600"
                    )}>
                      <FileText className="h-5 w-5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-semibold">{formatDirectory(item.directory)}</span>
                        <SourceBadge source={item.source} />
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                        <span>{item.document_count} 份标准文档</span>
                        <span>{item.clause_count} 条检查条款</span>
                        <span>{formatVersion(item.version)}</span>
                      </div>
                    </div>
                    <SelectionCheck selected={dir === item.directory} />
                  </button>
                ))}
              </div>
            ) : (
              <EmptyOption text="没有可用的标准目录" />
            )}
          </SelectionPanel>

          <SelectionPanel
            step="02"
            title="选择检查对象"
            description="系统只读取当前配置，不会修改、下发或删除任何规则。"
            icon={<Shield className="h-5 w-5" />}
          >
            {loadingOptions ? (
              <OptionSkeleton />
            ) : fws.length ? (
              <div className="space-y-2">
                {fws.map((item) => (
                  <button
                    key={item.firewall_id}
                    type="button"
                    aria-pressed={fw === item.firewall_id}
                    onClick={() => setFw(item.firewall_id)}
                    className={cn(
                      "group flex min-h-[92px] w-full cursor-pointer items-center gap-3 rounded-lg border bg-white p-3 text-left transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      fw === item.firewall_id
                        ? "border-primary bg-blue-50/60 shadow-sm"
                        : "border-slate-200 hover:border-primary/40 hover:bg-slate-50"
                    )}
                  >
                    <div className={cn(
                      "flex h-11 w-11 shrink-0 items-center justify-center rounded-lg",
                      fw === item.firewall_id ? "bg-primary text-white" : "bg-slate-100 text-slate-600"
                    )}>
                      <Server className="h-5 w-5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-semibold">{item.name}</span>
                        <Badge variant="outline">在线配置</Badge>
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                        <span>{item.firewall_id}</span>
                        <span>{item.vendor} {item.model}</span>
                        <span>{item.rule_count} 条规则</span>
                      </div>
                    </div>
                    <SelectionCheck selected={fw === item.firewall_id} />
                  </button>
                ))}
              </div>
            ) : (
              <EmptyOption text="没有可用的防火墙" />
            )}
          </SelectionPanel>
        </div>

        <Card className="overflow-hidden border-slate-200">
          <div className="flex flex-col gap-4 p-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex min-w-0 items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <ScanSearch className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <div className="text-sm font-semibold">扫描当前配置</div>
                <div className="mt-1 text-xs leading-relaxed text-muted-foreground">
                  {selectedDir && selectedFw
                    ? <>使用「{formatDirectory(selectedDir.directory)}」检查「{selectedFw.name}」，完成后自动保存一份不可变的审计基线。</>
                    : "请先选择标准与防火墙。"}
                </div>
              </div>
            </div>
            <Button
              className="h-10 shrink-0 px-5"
              onClick={() => startScan()}
              disabled={scanning || !dir || !fw}
            >
              {scanning ? <Loader2 className="h-4 w-4 animate-spin" /> : <ScanSearch className="h-4 w-4" />}
              {scanning ? "正在批量检查" : "扫描当前配置"}
              {!scanning && <ArrowRight className="h-4 w-4" />}
            </Button>
          </div>
          <div className="grid border-t bg-slate-50/80 sm:grid-cols-3">
            <FlowStep icon={<BookOpenCheck />} text="读取冻结前的当前标准" />
            <FlowStep icon={<Database />} text="读取当前防火墙配置" />
            <FlowStep icon={<LockKeyhole />} text="生成结果、报告和基线" />
          </div>
        </Card>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {scanning && !result && (
          <Card className="flex items-center gap-3 border-primary/20 p-6 text-sm text-muted-foreground">
            <Loader2 className="h-5 w-5 animate-spin text-primary" />
            <div>
              <div className="font-medium text-foreground">正在执行批量检查</div>
              <div className="mt-1 text-xs">读取标准和配置后，系统会逐条生成合规、违规或证据不足结论。</div>
            </div>
          </Card>
        )}

        {result && (
          <>
            <ScanSummary result={result} scanning={scanning} onRescan={startScan} />
            {result.config_diff && <DiffPanel diff={result.config_diff} />}
            <Card className="overflow-hidden border-slate-200">
              <div className="flex items-center justify-between border-b bg-slate-50/70 px-4 py-3">
                <div>
                  <div className="text-sm font-semibold">逐项检查结果</div>
                  <div className="mt-0.5 text-xs text-muted-foreground">点击检查项查看标准要求、实际证据与整改建议。</div>
                </div>
                <Badge variant="outline">{result.items.length} 项</Badge>
              </div>
              <div className="divide-y">
                {result.items.map((item) => (
                  <button
                    key={item.check_key}
                    onClick={() => setDetail(item)}
                    className="flex w-full cursor-pointer items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
                  >
                    <StatusIcon status={item.status} />
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-medium">{item.name}</div>
                      <div className="mt-0.5 truncate text-xs text-muted-foreground">
                        《{item.standard_name}》第 {item.clause_id} 条
                      </div>
                    </div>
                    <StatusBadge status={item.status} />
                    <ArrowRight className="h-4 w-4 text-muted-foreground" />
                  </button>
                ))}
              </div>
            </Card>
          </>
        )}

        {detail && <ItemDetail item={detail} onClose={() => setDetail(null)} />}
      </div>
    </div>
  );
}

function PageIntro() {
  return (
    <div className="overflow-hidden rounded-xl border border-blue-200 bg-gradient-to-r from-blue-950 to-blue-800 text-white shadow-sm">
      <div className="flex flex-col gap-4 p-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-white/10">
            <ScanSearch className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">合规扫描</h1>
            <p className="mt-1 max-w-2xl text-sm leading-relaxed text-blue-100">
              检查当前防火墙是否符合当前安全标准。每次扫描会生成结构化结果和 PDF，并冻结本次标准与配置供以后追溯。
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2 rounded-lg border border-white/15 bg-white/10 px-3 py-2 text-xs text-blue-50">
          <Info className="h-4 w-4" />
          当前检查，不修改设备
        </div>
      </div>
    </div>
  );
}

function SelectionPanel({
  step,
  title,
  description,
  icon,
  children,
}: {
  step: string;
  title: string;
  description: string;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <Card className="border-slate-200 p-4">
      <div className="mb-3 flex items-start gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-900 text-white">{icon}</div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-bold tracking-widest text-primary">STEP {step}</span>
            <h2 className="text-sm font-semibold">{title}</h2>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">{description}</p>
        </div>
      </div>
      {children}
    </Card>
  );
}

function SelectionCheck({ selected }: { selected: boolean }) {
  return (
    <div className={cn(
      "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border transition-colors",
      selected ? "border-primary bg-primary text-white" : "border-slate-300 bg-white text-transparent"
    )}>
      <Check className="h-3.5 w-3.5" />
    </div>
  );
}

function OptionSkeleton() {
  return <div className="h-[92px] animate-pulse rounded-lg border bg-slate-100" />;
}

function EmptyOption({ text }: { text: string }) {
  return <div className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">{text}</div>;
}

function SourceBadge({ source }: { source: string }) {
  return source === "pandawiki"
    ? <Badge variant="default">PandaWiki 当前内容</Badge>
    : <Badge variant="outline">本地标准</Badge>;
}

function FlowStep({ icon, text }: { icon: React.ReactNode; text: string }) {
  return (
    <div className="flex items-center gap-2 border-b px-4 py-2.5 text-xs text-muted-foreground last:border-b-0 sm:border-b-0 sm:border-r sm:last:border-r-0 [&_svg]:h-3.5 [&_svg]:w-3.5 [&_svg]:text-primary">
      {icon}
      {text}
    </div>
  );
}

function ScanSummary({
  result,
  scanning,
  onRescan,
}: {
  result: ScanResult;
  scanning: boolean;
  onRescan: (baselineId?: string) => void;
}) {
  return (
    <Card className="border-slate-200 p-4">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-sm font-semibold">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            扫描完成
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            {result.firewall.name} · {formatVersion(result.document_version)} · {formatDate(result.created_at)}
          </div>
          {result.baseline_name && (
            <div className="mt-1 text-xs text-muted-foreground">
              已冻结为审计基线，可在“基线管理”中追溯和重新扫描。
            </div>
          )}
        </div>
        <div className="flex gap-2">
          {result.config_diff && (
            <Button variant="outline" size="sm" onClick={() => onRescan(result.baseline_id)} disabled={scanning}>
              <RefreshCw className={cn("h-3.5 w-3.5", scanning && "animate-spin")} /> 按此基线重扫
            </Button>
          )}
          {result.report_id && (
            <a href={api.reportDownloadUrl(result.report_id)} download>
              <Button size="sm"><FileDown className="h-3.5 w-3.5" /> 下载 PDF 报告</Button>
            </a>
          )}
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 text-center sm:grid-cols-4">
        <StatBox label="总检查项" value={result.summary.total} />
        <StatBox label="合规" value={result.summary.compliant} tone="success" />
        <StatBox label="不合规" value={result.summary.non_compliant} tone="destructive" />
        <StatBox label="证据不足" value={result.summary.insufficient} tone="warning" />
      </div>
    </Card>
  );
}

function StatBox({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className={cn(
      "rounded-lg border p-3",
      tone === "success" && "border-green-200 bg-green-50",
      tone === "destructive" && "border-red-200 bg-red-50",
      tone === "warning" && "border-amber-200 bg-amber-50"
    )}>
      <div className={cn(
        "text-2xl font-bold",
        tone === "success" && "text-green-700",
        tone === "destructive" && "text-red-700",
        tone === "warning" && "text-amber-700"
      )}>{value}</div>
      <div className="text-xs text-muted-foreground">{label}</div>
    </div>
  );
}

function DiffPanel({ diff }: { diff: ConfigDiff }) {
  if (!diff.summary.added && !diff.summary.removed && !diff.summary.modified) {
    return (
      <Card className="flex items-center gap-3 border-emerald-200 bg-emerald-50/70 p-4 text-sm">
        <CheckCircle2 className="h-5 w-5 text-emerald-600" />
        <div>
          <div className="font-medium text-emerald-900">配置与基线一致</div>
          <div className="mt-0.5 text-xs text-emerald-700">没有新增、删除或修改的防火墙规则。</div>
        </div>
      </Card>
    );
  }
  return (
    <Card className="border-slate-200 p-4">
      <div className="mb-3 flex items-center gap-2 text-sm font-semibold">
        <GitCompare className="h-4 w-4 text-primary" />
        相对基线的配置变化
        <span className="text-xs font-normal text-muted-foreground">
          新增 {diff.summary.added} · 删除 {diff.summary.removed} · 修改 {diff.summary.modified}
        </span>
      </div>
      <div className="space-y-2 text-sm">
        {diff.added.map((rule) => <RuleRow key={rule.id} change="新增" rule={rule} />)}
        {diff.removed.map((rule) => <RuleRow key={rule.id} change="删除" rule={rule} />)}
        {diff.modified.map((item) => (
          <div key={item.rule_id} className="rounded-lg border px-3 py-2">
            <div className="mb-1.5 flex items-center gap-2">
              <Badge variant="warning">已修改</Badge>
              <span className="font-mono text-xs">{item.rule_id}</span>
            </div>
            <div className="space-y-1">
              {item.changes.map((change) => (
                <div key={change.field} className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="w-20 text-muted-foreground">{change.field}</span>
                  <span className="rounded bg-red-50 px-1.5 py-0.5 font-mono text-red-700 line-through">{String(change.old ?? "（空）")}</span>
                  <ArrowRight className="h-3 w-3 text-muted-foreground" />
                  <span className="rounded bg-green-50 px-1.5 py-0.5 font-mono text-green-700">{String(change.new ?? "（空）")}</span>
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
  return (
    <div className="flex items-center gap-3 rounded-lg border px-3 py-2">
      <Badge variant={change === "新增" ? "success" : "destructive"}>{change}</Badge>
      <span className="font-mono text-xs">{rule.id}</span>
      <span className="flex-1 text-xs text-muted-foreground">
        {rule.source ?? "（无来源）"} → {rule.destination}:{rule.port}（{rule.protocol}）{rule.action}
      </span>
    </div>
  );
}

function ItemDetail({ item, onClose }: { item: ScanItem; onClose: () => void }) {
  return (
    <Card className="border-slate-200 p-5">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <StatusIcon status={item.status} />
          <h3 className="font-semibold">{item.name}</h3>
          <StatusBadge status={item.status} />
        </div>
        <Button variant="ghost" size="sm" onClick={onClose}><ArrowLeft className="h-3.5 w-3.5" /> 收起详情</Button>
      </div>
      <div className="space-y-4 text-sm">
        <div>
          <div className="mb-1 text-xs font-semibold text-muted-foreground">标准依据</div>
          <div className="rounded-lg border-l-2 border-primary/50 bg-accent/50 px-3 py-2">
            《{item.standard_name}》{item.chapter} · 第 {item.clause_id} 条
            <div className="mt-1 text-muted-foreground">{item.requirement}</div>
          </div>
        </div>
        <div>
          <div className="mb-1 text-xs font-semibold text-muted-foreground">
            实际配置 / 证据{item.matched_rules.length > 0 && `（涉及规则：${item.matched_rules.join(", ")}）`}
          </div>
          <div className="rounded-lg border bg-muted/40 px-3 py-2 font-mono text-xs leading-relaxed">{item.evidence}</div>
        </div>
        {item.status === "INSUFFICIENT_EVIDENCE" && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
            证据不足，无法判断——系统不会在缺少证据时强行给出合规或不合规结论。
          </div>
        )}
        {item.remediation && (
          <div>
            <div className="mb-1 text-xs font-semibold text-muted-foreground">整改建议（不自动执行）</div>
            <div className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">{item.remediation}</div>
          </div>
        )}
      </div>
    </Card>
  );
}

function formatDirectory(value: string) {
  return value === "PandaWiki 知识库" ? "银行防火墙安全标准" : value;
}

function formatVersion(value: string) {
  return !value || value.toLowerCase() === "live" ? "使用当前发布内容" : `版本 ${value}`;
}

function formatDate(value: string) {
  const normalized = /Z$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`;
  return new Date(normalized).toLocaleString("zh-CN", { hour12: false });
}
