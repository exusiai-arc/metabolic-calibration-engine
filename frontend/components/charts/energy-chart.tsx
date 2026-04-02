"use client";

import {
  ComposedChart,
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

export default function EnergyChart({ data, height = 210 }: Props) {
  if (data.length === 0) return null;
  const intv = Math.max(1, Math.floor(data.length / 10));

  return (
    <>
      <div className="text-[9px] text-muted font-mono ml-0.5 mb-[-2px]">kcal</div>
      <ResponsiveContainer width="100%" height={height}>
        <ComposedChart data={data}>
          <defs>
            <linearGradient id="bmrG" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={colors.accentPurple} stopOpacity={0.25} />
              <stop offset="100%" stopColor={colors.accentPurple} stopOpacity={0.02} />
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
                <div style={{ color: colors.accentPurple }}>BMR: {d.bmrEstimate != null ? `${fmtNum(Math.round(d.bmrEstimate))} kcal` : "—"}</div>
                <div style={{ color: colors.accentRedLight }}>TDEE: {d.tdee != null ? `${fmtNum(Math.round(d.tdee))} kcal` : "—"}</div>
                <div style={{ color: colors.accentGreen }}>Intake: {d.intakeInferred != null ? `${fmtNum(Math.round(d.intakeInferred))} kcal` : "—"}</div>
              </div>
            );
          }} />
          <Area type="monotone" dataKey="bmrEstimate" fill="url(#bmrG)" stroke={colors.accentPurple} strokeWidth={1} name="BMR" />
          <Line type="monotone" dataKey="tdee" stroke={colors.accentRedLight} strokeWidth={1.5} dot={false} strokeDasharray="6 3" name="TDEE" />
          <Line type="monotone" dataKey="intakeInferred" stroke={colors.accentGreen} strokeWidth={1.5} dot={false} name="Intake" connectNulls />
        </ComposedChart>
      </ResponsiveContainer>
      <div className="flex gap-4 mt-2 justify-center">
        {[
          { c: colors.accentPurple, l: "BMR", line: false },
          { c: colors.accentRedLight, l: "TDEE (BMR + active)", line: true },
          { c: colors.accentGreen, l: "Inferred Intake", line: true },
        ].map((p) => (
          <div key={p.l} className="flex items-center gap-1.5 text-[10px] text-muted">
            <div className={p.line ? "w-3.5 h-[2px] rounded-sm" : "w-3.5 h-[3px] rounded-sm"} style={{ background: p.c }} />
            {p.l}
          </div>
        ))}
      </div>
    </>
  );
}
