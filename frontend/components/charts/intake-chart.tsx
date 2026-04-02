"use client";

import {
  ComposedChart,
  Bar,
  Line,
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

export default function IntakeChart({ data, height = 230 }: Props) {
  if (data.length === 0) return null;
  const intv = Math.max(1, Math.floor(data.length / 10));
  const barSize = data.length > 60 ? 3 : data.length > 30 ? 5 : data.length > 14 ? 8 : 14;

  const validIntakes = data
    .map((d) => d.intakeInferred)
    .filter((v): v is number => v !== null);
  const avgIntake =
    validIntakes.length > 0
      ? Math.round(validIntakes.reduce((s, v) => s + v, 0) / validIntakes.length)
      : 0;

  return (
    <>
      <div className="text-[9px] text-muted font-mono ml-0.5 mb-[-2px]">kcal</div>
      <ResponsiveContainer width="100%" height={height}>
        <ComposedChart data={data} barSize={barSize}>
          <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
          <XAxis
            dataKey="date"
            tick={{ fill: colors.tickFill, fontSize: 9 }}
            interval={intv}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={[0, "auto"]}
            tick={{ fill: colors.tickFill, fontSize: 10 }}
            axisLine={false}
            tickLine={false}
            width={40}
            allowDecimals={false}
            tickFormatter={(v: number) => v.toLocaleString()}
          />
          <Tooltip
            content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              const d = payload[0]?.payload as DailySummary | undefined;
              if (!d) return null;
              const intake = d.intakeInferred;
              const ma = d.intakeMa7d;
              const tdee = d.tdee;
              const diff = intake != null && tdee != null ? intake - tdee : null;
              return (
                <div style={tooltipStyle}>
                  <div style={{ fontWeight: 600, marginBottom: 4 }}>{fmtLabel(String(label))}</div>
                  <div>Intake: {intake != null ? `${fmtNum(Math.round(intake))} kcal` : "—"}</div>
                  <div>7-Day MA: {ma != null ? `${fmtNum(Math.round(ma))} kcal` : "—"}</div>
                  <div>TDEE: {tdee != null ? `${fmtNum(Math.round(tdee))} kcal` : "—"}</div>
                  {diff != null && (
                    <div style={{ marginTop: 4, color: diff > 0 ? "#f87171" : "#a3e635" }}>
                      {diff > 0 ? "+" : ""}{fmtNum(Math.round(diff))} kcal {diff > 0 ? "surplus" : "deficit"}
                    </div>
                  )}
                </div>
              );
            }}
          />
          <Bar dataKey="intakeInferred" radius={[2, 2, 0, 0]} name="Daily Intake">
            {data.map((d, i) => (
              <Cell
                key={i}
                fill={
                  d.intakeInferred !== null &&
                  d.tdee !== null &&
                  d.intakeInferred > d.tdee
                    ? "rgba(248,113,113,0.35)"
                    : "rgba(163,230,53,0.25)"
                }
              />
            ))}
          </Bar>
          <Line
            type="monotone"
            dataKey="intakeMa7d"
            stroke={colors.accentGreen}
            strokeWidth={2.5}
            dot={false}
            name="7-Day MA"
          />
          <ReferenceLine
            y={avgIntake}
            stroke="rgba(163,230,53,0.2)"
            strokeDasharray="6 4"
            label={{
              value: `${avgIntake} kcal avg`,
              fill: "rgba(163,230,53,0.4)",
              fontSize: 9,
              position: "right",
            }}
          />
        </ComposedChart>
      </ResponsiveContainer>
      <div className="flex gap-4 mt-2 justify-center">
        <Legend color="rgba(163,230,53,0.25)" label="Deficit day" />
        <Legend color="rgba(248,113,113,0.35)" label="Surplus day" />
        <Legend color={colors.accentGreen} label="7-day MA" line />
      </div>
    </>
  );
}

function Legend({ color, label, line }: { color: string; label: string; line?: boolean }) {
  return (
    <div className="flex items-center gap-1.5 text-[10px] text-muted">
      <div
        className={line ? "w-3.5 h-[3px] rounded-sm" : "w-2.5 h-2.5 rounded-sm"}
        style={{ background: color }}
      />
      {label}
    </div>
  );
}
