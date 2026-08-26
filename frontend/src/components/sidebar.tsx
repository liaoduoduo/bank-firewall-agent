"use client";

// 左侧导航：AI 助手 / 合规扫描 / 基线管理
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ShieldCheck, ScanSearch, DatabaseBackup, Lock } from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "AI 助手", icon: ShieldCheck },
  { href: "/scan", label: "合规扫描", icon: ScanSearch },
  { href: "/baselines", label: "基线管理", icon: DatabaseBackup },
];

export function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="flex w-56 shrink-0 flex-col border-r bg-[hsl(221_45%_22%)] text-white">
      <div className="flex items-center gap-2.5 px-5 py-5 border-b border-white/10">
        <div className="flex h-9 w-9 items-center justify-center rounded-md bg-primary">
          <Lock className="h-5 w-5" />
        </div>
        <div>
          <div className="text-sm font-semibold leading-tight">防火墙 AI 合规助手</div>
          <div className="text-[11px] text-white/50">Firewall Compliance AI</div>
        </div>
      </div>
      <nav className="flex-1 space-y-1 p-3">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2.5 text-sm transition-colors",
                active
                  ? "bg-white/15 font-medium text-white"
                  : "text-white/65 hover:bg-white/10 hover:text-white"
              )}
            >
              <Icon className="h-4 w-4" />
              {label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t border-white/10 px-5 py-3 text-[11px] leading-relaxed text-white/40">
        只读分析 · 不修改防火墙
        <br />
        证据不足不强行判定
      </div>
    </aside>
  );
}
