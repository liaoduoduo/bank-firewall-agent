"use client";

// 三态合规状态徽章与图标（扫描页与基线页共用）
import { ShieldCheck, ShieldX, ShieldQuestion } from "lucide-react";
import { Badge } from "@/components/ui";
import type { ScanStatus } from "@/lib/api";

export function StatusBadge({ status }: { status: ScanStatus }) {
  if (status === "COMPLIANT") return <Badge variant="success">合规</Badge>;
  if (status === "NON_COMPLIANT") return <Badge variant="destructive">不合规</Badge>;
  return <Badge variant="warning">证据不足</Badge>;
}

export function StatusIcon({ status }: { status: ScanStatus }) {
  if (status === "COMPLIANT") return <ShieldCheck className="h-4 w-4 shrink-0 text-green-600" />;
  if (status === "NON_COMPLIANT") return <ShieldX className="h-4 w-4 shrink-0 text-red-600" />;
  return <ShieldQuestion className="h-4 w-4 shrink-0 text-amber-600" />;
}
