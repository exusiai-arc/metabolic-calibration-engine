"use client";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Cell,
} from "recharts";
import type { DailySummary } from "@/lib/types";
import { tooltipStyle, fmtNum, fmtLabel } from "@/components/ui/tooltip-style";
import { colors } from "@/lib/theme/colors";

interface Props {
  data: DailySummary[];
  height?: number;
}

interface SurplusRow {
  date: string;
  surplus: number | null;
}

export default function SurplusDeficitChart({ data, height = 150 }: Props) {
  if (data.length === 0) return null;

  // Compute surplus/deficit: intake - TDEE (positive = surplus, negative = deficit)
  const rows: SurplusRow[] = data.map((d) => ({
    date: d.date,
    surplus:
      d.intakeInferred != null && d.tdee != null
        ? Math.round(d.intakeInferred - d.tdee)
        : null,
  }));

  const hasData = rows.some((r) => r.surplus !== null);
  if (!hasData) return null;

  const intv = Math.max(1, Math.floor(data.length / 10));
  const barSize = data.length > 60 ? 3 : data.length > 30 ? 5 : data.length > 14 ? 8 : 14;

  return (
    <>
      <div className="text-[9px] text-muted font-mono ml-0.5 mb-[-2px]">kcal</div>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={rows} barSize={barSize}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
          <XAxis
            dataKey="date"
            tick={{ fill: "#555", fontSize: 8 }}
            interval={intv}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: "#555", fontSize: 9 }}
            axisLine={false}
            tickLine={false}
            width={40}
            allowDecimals={false}
            tickFormatter={(v: number) => v.toLocaleString()}
          />
          <Tooltip
            content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              const val = payload[0]?.value as number | undefined;
              if (val == null) return null;
              const isSurplus = val >= 0;
              return (
                <div style={tooltipStyle}>
                  <div style={{ fontWeight: 600, marginBottom: 4 }}>{fmtLabel(label)}</div>
                  <div style={{ color: isSurplus ? colors.accentRedLight : colors.accentGreen }}>
                    {isSurplus ? "Surplus" : "Deficit"}: {fmtNum(Math.abs(val))} kcal
                  </div>
                </div>
              );
            }}
          />
          <ReferenceLine y={0} stroke="rgba(255,255,255,0.15)" strokeWidth={1} />
          <Bar dataKey="surplus" radius={[2, 2, 2, 2]} name="Surplus / Deficit">
            {rows.map((r, i) => (
              <Cell
                key={i}
                fill={
                  r.surplus == null
                    ? "transparent"
                    : r.surplus >= 0
                      ? "rgba(248,113,113,0.45)"
                      : "rgba(163,230,53,0.35)"
                }
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <div className="flex gap-4 mt-1.5 justify-center">
        <div className="flex items-center gap-1.5 text-[9px] text-muted">
          <div className="w-2.5 h-2.5 rounded-sm" style={{ background: "rgba(163,230,53,0.35)" }} />
          Deficit (burned more)
        </div>
        <div className="flex items-center gap-1.5 text-[9px] text-muted">
          <div className="w-2.5 h-2.5 rounded-sm" style={{ background: "rgba(248,113,113,0.45)" }} />
          Surplus (ate more)
        </div>
      </div>
    </>
  );
}
