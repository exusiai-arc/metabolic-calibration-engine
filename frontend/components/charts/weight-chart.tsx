"use client";

import {
  ComposedChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import type { DailySummary } from "@/lib/types";
import { tooltipStyle, fmtTooltip, fmtLabel } from "@/components/ui/tooltip-style";
import { colors } from "@/lib/theme/colors";

interface Props {
  data: DailySummary[];
  height?: number;
}

export default function WeightChart({ data, height = 190 }: Props) {
  if (data.length === 0) return null;
  const intv = Math.max(1, Math.floor(data.length / 10));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
        <XAxis
          dataKey="date"
          tick={{ fill: colors.tickFill, fontSize: 9 }}
          interval={intv}
          axisLine={false}
          tickLine={false}
        />
        <YAxis
          domain={["dataMin - 0.4", "dataMax + 0.4"]}
          tick={{ fill: colors.tickFill, fontSize: 10 }}
          axisLine={false}
          tickLine={false}
          width={36}
        />
        <Tooltip
          contentStyle={tooltipStyle}
          formatter={fmtTooltip("kg")}
          labelFormatter={fmtLabel}
        />
        <Line
          type="monotone"
          dataKey="wRaw"
          stroke="none"
          dot={{ r: 2, fill: "rgba(255,255,255,0.13)", strokeWidth: 0 }}
          name="Raw"
          connectNulls={false}
        />
        <Line
          type="monotone"
          dataKey="wSmooth"
          stroke={colors.accentGreen}
          strokeWidth={2.5}
          dot={false}
          name="Smoothed"
        />
      </ComposedChart>
    </ResponsiveContainer>
  );
}
