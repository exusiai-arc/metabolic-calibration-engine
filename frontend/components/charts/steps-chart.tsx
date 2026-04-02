"use client";

import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine, Cell } from "recharts";
import type { DailySummary } from "@/lib/types";
import { tooltipStyle, fmtNum, fmtLabel } from "@/components/ui/tooltip-style";
import { colors } from "@/lib/theme/colors";

interface Props { data: DailySummary[]; height?: number }

export default function StepsChart({ data, height = 110 }: Props) {
  if (data.length === 0) return null;
  const intv = Math.max(1, Math.floor(data.length / 10));
  const barSize = data.length > 30 ? 4 : data.length > 14 ? 7 : 12;

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} barSize={barSize}>
        <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
        <XAxis dataKey="date" tick={{ fill: colors.tickFill, fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
        <YAxis domain={[0, "auto"]} tick={{ fill: colors.tickFill, fontSize: 9 }} axisLine={false} tickLine={false} width={32} />
        <Tooltip content={({ active, payload, label }) => {
          if (!active || !payload?.length) return null;
          const v = payload[0]?.value;
          return (
            <div style={tooltipStyle}>
              <div style={{ fontWeight: 600, marginBottom: 2 }}>{fmtLabel(label)}</div>
              <div>{typeof v === "number" ? `${fmtNum(v)} steps` : "—"}</div>
            </div>
          );
        }} />
        <ReferenceLine y={10000} stroke="rgba(163,230,53,0.15)" strokeDasharray="4 4" />
        <Bar dataKey="steps" radius={[2, 2, 0, 0]} name="Steps">
          {data.map((d, i) => (
            <Cell key={i} fill={
              (d.steps ?? 0) >= 10000 ? colors.accentGreen
              : (d.steps ?? 0) >= 6000 ? "rgba(163,230,53,0.35)"
              : "rgba(163,230,53,0.12)"
            } />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
