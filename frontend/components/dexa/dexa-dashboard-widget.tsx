"use client";

import Link from "next/link";
import type { DexaScan } from "@/lib/types";

interface Props {
  scans: DexaScan[];
}

export default function DexaDashboardWidget({ scans }: Props) {
  if (scans.length === 0) {
    return (
      <div className="bg-surface-raised border border-border-faint rounded-xl px-4 py-4 flex-1 min-w-[140px]">
        <div className="text-[10px] text-muted uppercase tracking-widest font-semibold mb-1">
          DEXA
        </div>
        <div className="text-sm text-muted mb-2">No scans yet</div>
        <Link
          href="/dexa"
          className="text-xs text-accent-green hover:underline"
        >
          Add your first DEXA scan
        </Link>
      </div>
    );
  }

  const latest = scans[scans.length - 1];
  const daysSince = Math.floor(
    (Date.now() - new Date(latest.scanDate).getTime()) / (1000 * 60 * 60 * 24)
  );
  const daysColor =
    daysSince < 90
      ? "#a3e635"
      : daysSince < 120
        ? "#f59e0b"
        : "#f85050";

  return (
    <div className="bg-surface-raised border border-border-faint rounded-xl px-4 py-4 flex-1 min-w-[140px]">
      <div className="text-[10px] text-muted uppercase tracking-widest font-semibold mb-1">
        DEXA
      </div>
      <div className="flex items-baseline gap-1">
        <span className="text-2xl font-bold font-mono" style={{ color: daysColor }}>
          {daysSince}
        </span>
        <span className="text-xs text-muted">days ago</span>
      </div>
      <div className="text-[10px] text-muted mt-1">
        BF: {latest.bodyFatPct.toFixed(1)}% · Next scan: ~{new Date(new Date(latest.scanDate).getTime() + 90 * 86400000).toLocaleDateString("en-US", { month: "short", day: "numeric" })}
      </div>
      <Link href="/dexa" className="text-[10px] text-accent-green hover:underline mt-1 block">
        View details
      </Link>
    </div>
  );
}
