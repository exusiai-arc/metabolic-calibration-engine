"use client";

import { ComposedChart, Area, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import type { DailySummary } from "@/lib/types";
import { tooltipStyle, fmtNum, fmtLabel } from "@/components/ui/tooltip-style";
import { colors } from "@/lib/theme/colors";

interface Props { data: DailySummary[]; height?: number }

export default function HeartRateChart({ data, height = 120 }: Props) {
  if (data.length === 0) return null;
  const intv = Math.max(1, Math.floor(data.length / 10));

  return (
    <>
      <ResponsiveContainer width="100%" height={height}>
        <ComposedChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
          <XAxis dataKey="date" tick={{ fill: colors.tickFill, fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
          <YAxis domain={[50, 110]} tick={{ fill: colors.tickFill, fontSize: 9 }} axisLine={false} tickLine={false} width={32} />
          <Tooltip content={({ active, payload, label }) => {
            if (!active || !payload?.length) return null;
            const d = payload[0]?.payload;
            return (
              <div style={tooltipStyle}>
                <div style={{ fontWeight: 600, marginBottom: 2 }}>{fmtLabel(label)}</div>
                <div>Avg HR: {d?.avgHr != null ? `${fmtNum(d.avgHr)} bpm` : "—"}</div>
                <div>Resting: {d?.restingHr != null ? `${fmtNum(d.restingHr)} bpm` : "—"}</div>
              </div>
            );
          }} />
          <Area type="monotone" dataKey="avgHr" fill="rgba(248,80,80,0.05)" stroke="none" name="Avg HR" />
          <Line type="monotone" dataKey="avgHr" stroke={colors.accentRedLight} strokeWidth={1.5} dot={false} name="Avg HR" />
          <Line type="monotone" dataKey="restingHr" stroke="rgba(248,113,113,0.3)" strokeWidth={1} dot={false} strokeDasharray="4 3" name="Resting HR" />
        </ComposedChart>
      </ResponsiveContainer>
      <div className="flex gap-3.5 mt-1.5 justify-center">
        <div className="flex items-center gap-1.5 text-[10px] text-muted">
          <div className="w-3.5 h-0.5 rounded-sm" style={{ background: colors.accentRedLight }} />Average HR
        </div>
        <div className="flex items-center gap-1.5 text-[10px] text-muted">
          <div className="w-3.5 h-0.5 rounded-sm" style={{ background: "rgba(248,113,113,0.35)" }} />Resting HR
        </div>
      </div>
    </>
  );
}
