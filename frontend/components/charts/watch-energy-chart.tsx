"use client";

import {
  AreaChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import type { DailySummary } from "@/lib/types";
import { tooltipStyle, fmtNum, fmtLabel } from "@/components/ui/tooltip-style";
import { colors } from "@/lib/theme/colors";

interface Props {
  data: DailySummary[];
  height?: number;
}

export default function WatchEnergyChart({ data, height = 190 }: Props) {
  if (data.length === 0) return null;

  // Hide if no Apple Watch data at all
  const hasWatchData = data.some((d) => d.awBasal !== null || d.awActive !== null);
  if (!hasWatchData) return null;

  const intv = Math.max(1, Math.floor(data.length / 10));

  return (
    <>
      <div className="text-[9px] text-muted font-mono ml-0.5 mb-[-2px]">kcal</div>
      <ResponsiveContainer width="100%" height={height}>
        <AreaChart data={data}>
          <defs>
            <linearGradient id="awBasalG" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#a78bfa" stopOpacity={0.25} />
              <stop offset="100%" stopColor="#a78bfa" stopOpacity={0.02} />
            </linearGradient>
            <linearGradient id="awActiveG" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={colors.accentBlue} stopOpacity={0.25} />
              <stop offset="100%" stopColor={colors.accentBlue} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
          <XAxis dataKey="date" tick={{ fill: colors.tickFill, fontSize: 9 }} interval={intv} axisLine={false} tickLine={false} />
          <YAxis domain={[0, "auto"]} tick={{ fill: colors.tickFill, fontSize: 10 }} axisLine={false} tickLine={false} width={40} allowDecimals={false} tickFormatter={(v: number) => v.toLocaleString()} />
          <Tooltip content={({ active, payload, label }) => {
            if (!active || !payload?.length) return null;
            const d = payload[0]?.payload as DailySummary | undefined;
            if (!d) return null;
            return (
              <div style={tooltipStyle}>
                <div style={{ fontWeight: 600, marginBottom: 4 }}>{fmtLabel(label)}</div>
                <div style={{ color: "#a78bfa" }}>Resting: {d.awBasal != null ? `${fmtNum(Math.round(d.awBasal))} kcal` : "—"}</div>
                <div style={{ color: colors.accentBlue }}>Active: {d.awActive != null ? `${fmtNum(Math.round(d.awActive))} kcal` : "—"}</div>
                <div style={{ color: "#94a3b8", fontWeight: 600, borderTop: "1px solid rgba(255,255,255,0.08)", paddingTop: 3, marginTop: 3 }}>
                  Total: {d.awTotal != null ? `${fmtNum(Math.round(d.awTotal))} kcal` : "—"}
                </div>
              </div>
            );
          }} />
          <Area type="monotone" dataKey="awBasal" stackId="1" fill="url(#awBasalG)" stroke="#a78bfa" strokeWidth={1} name="Resting" />
          <Area type="monotone" dataKey="awActive" stackId="1" fill="url(#awActiveG)" stroke={colors.accentBlue} strokeWidth={1} name="Active" />
          <Line type="monotone" dataKey="awTotal" stroke="#94a3b8" strokeWidth={1.5} dot={false} strokeDasharray="6 3" name="Total" connectNulls />
        </AreaChart>
      </ResponsiveContainer>
      <div className="flex gap-4 mt-2 justify-center">
        {[
          { c: "#a78bfa", l: "Resting (basal)" },
          { c: colors.accentBlue, l: "Active" },
          { c: "#94a3b8", l: "Total", line: true },
        ].map((p) => (
          <div key={p.l} className="flex items-center gap-1.5 text-[10px] text-muted">
            <div className={"line" in p ? "w-3.5 h-[2px] rounded-sm" : "w-3.5 h-[3px] rounded-sm"} style={{ background: p.c }} />
            {p.l}
          </div>
        ))}
      </div>
    </>
  );
}
