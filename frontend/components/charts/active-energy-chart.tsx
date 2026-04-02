"use client";

import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from "recharts";
import type { DailySummary } from "@/lib/types";
import { tooltipStyle, fmtNum, fmtLabel } from "@/components/ui/tooltip-style";
import { colors } from "@/lib/theme/colors";

interface Props { data: DailySummary[]; height?: number }

export default function ActiveEnergyChart({ data, height = 110 }: Props) {
  if (data.length === 0) return null;
  const intv = Math.max(1, Math.floor(data.length / 10));
  const barSize = data.length > 30 ? 4 : data.length > 14 ? 7 : 12;

  return (
    <>
    <div className="text-[8px] text-muted font-mono ml-0.5 mb-[-2px]">kcal</div>
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} barSize={barSize}>
        <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
        <XAxis dataKey="date" tick={{ fill: colors.tickFill, fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
        <YAxis domain={[0, "auto"]} tick={{ fill: colors.tickFill, fontSize: 9 }} axisLine={false} tickLine={false} width={36} allowDecimals={false} tickFormatter={(v: number) => v.toLocaleString()} />
        <Tooltip content={({ active, payload, label }) => {
          if (!active || !payload?.length) return null;
          const v = payload[0]?.value;
          return (
            <div style={tooltipStyle}>
              <div style={{ fontWeight: 600, marginBottom: 2 }}>{fmtLabel(label)}</div>
              <div>{typeof v === "number" ? `${fmtNum(Math.round(v))} kcal` : "—"}</div>
            </div>
          );
        }} />
        <Bar dataKey="awActive" radius={[2, 2, 0, 0]} name="Active kcal">
          {data.map((d, i) => (
            <Cell key={i} fill={
              (d.awActive ?? 0) >= 500 ? colors.accentBlue
              : (d.awActive ?? 0) >= 300 ? "rgba(96,165,250,0.4)"
              : "rgba(96,165,250,0.12)"
            } />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
    </>
  );
}
