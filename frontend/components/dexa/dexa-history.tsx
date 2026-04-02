"use client";

import type { DexaScan } from "@/lib/types";

interface Props {
  scans: DexaScan[];
  onDelete: (date: string) => void;
}

export default function DexaHistory({ scans, onDelete }: Props) {
  if (scans.length === 0) {
    return <p className="text-sm text-muted">No DEXA scans recorded yet.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs">
        <thead>
          <tr className="text-[10px] text-muted uppercase tracking-widest border-b border-border-subtle">
            <th className="text-left py-2 px-2 font-semibold">Date</th>
            <th className="text-right py-2 px-2 font-semibold">BF%</th>
            <th className="text-right py-2 px-2 font-semibold">FM</th>
            <th className="text-right py-2 px-2 font-semibold">FFM</th>
            <th className="text-right py-2 px-2 font-semibold">BMC</th>
            <th className="text-right py-2 px-2 font-semibold">Interval</th>
            <th className="text-right py-2 px-2 font-semibold">ε</th>
            <th className="text-right py-2 px-2 font-semibold">BMR</th>
            <th className="text-right py-2 px-2 font-semibold">P</th>
            <th className="py-2 px-2"></th>
          </tr>
        </thead>
        <tbody>
          {[...scans].reverse().map((scan) => (
            <tr key={scan.scanDate} className="border-b border-white/[0.03] hover:bg-white/[0.02]">
              <td className="py-2 px-2 font-mono text-foreground">{scan.scanDate}</td>
              <td className="py-2 px-2 text-right font-mono">{scan.bodyFatPct.toFixed(1)}%</td>
              <td className="py-2 px-2 text-right font-mono">{scan.fatMassKg.toFixed(1)}</td>
              <td className="py-2 px-2 text-right font-mono">{scan.ffmKg.toFixed(1)}</td>
              <td className="py-2 px-2 text-right font-mono">{scan.bmcKg.toFixed(1)}</td>
              <td className="py-2 px-2 text-right font-mono text-muted">
                {scan.intervalDays != null ? `${scan.intervalDays}d` : "—"}
              </td>
              <td className="py-2 px-2 text-right font-mono text-muted">
                {scan.epsilonEffective != null ? scan.epsilonEffective.toFixed(0) : "—"}
              </td>
              <td className="py-2 px-2 text-right font-mono text-muted">
                {scan.bmrEmpirical != null ? scan.bmrEmpirical.toFixed(0) : "—"}
              </td>
              <td className="py-2 px-2 text-right font-mono text-muted">
                {scan.partitionRatio != null ? scan.partitionRatio.toFixed(2) : "—"}
              </td>
              <td className="py-2 px-2">
                <button
                  onClick={() => onDelete(scan.scanDate)}
                  className="text-accent-red/50 hover:text-accent-red text-[10px] cursor-pointer"
                >
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
