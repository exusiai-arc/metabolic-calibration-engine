"use client";

import { useMemo } from "react";
import { ComposedChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import type { DailySummary, DexaScan } from "@/lib/types";
import { tooltipStyle, fmtTooltip, fmtLabel } from "@/components/ui/tooltip-style";
import { colors } from "@/lib/theme/colors";

interface Props {
  data: DailySummary[];
  dexaScans?: DexaScan[];
  height?: number;
}

export default function BodyCompositionChart({ data, dexaScans = [], height = 130 }: Props) {
  const hasInBody = data.some((d) => d.bodyFatPct !== null);
  const hasDexa = dexaScans.length > 0;

  if (!hasInBody && !hasDexa) return null;

  // Merge DEXA scan values into daily data for charting
  const enrichedData = useMemo(() => {
    if (dexaScans.length === 0) return data;
    const dexaByDate = new Map(
      dexaScans.map((s) => [s.scanDate, s])
    );
    return data.map((d) => {
      const scan = dexaByDate.get(d.date);
      if (!scan) return d;
      return {
        ...d,
        dexaBfPct: scan.bodyFatPct,
        dexaFfmKg: scan.ffmKg,
      };
    });
  }, [data, dexaScans]);

  const intv = Math.max(1, Math.floor(data.length / 10));
  const label = hasDexa ? "InBody (raw)" : "InBody (uncalibrated)";

  return (
    <div className="space-y-4">
      {/* Body Fat % */}
      <div>
        <div className="flex justify-between items-baseline mb-2">
          <span className="text-[10px] text-[#606060] font-semibold uppercase tracking-wider">Body Fat %</span>
          <span className="text-[10px] text-muted font-mono">{label}</span>
        </div>
        <ResponsiveContainer width="100%" height={height}>
          <ComposedChart data={enrichedData}>
            <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
            <XAxis dataKey="date" tick={{ fill: colors.tickFill, fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
            <YAxis tick={{ fill: colors.tickFill, fontSize: 9 }} axisLine={false} tickLine={false} width={32} />
            <Tooltip contentStyle={tooltipStyle} formatter={fmtTooltip("%")} labelFormatter={fmtLabel} />
            <Line
              type="monotone"
              dataKey="bodyFatPct"
              stroke={colors.accentGreen}
              strokeWidth={1.5}
              strokeDasharray={hasDexa ? undefined : "6 3"}
              strokeOpacity={hasDexa ? 0.4 : 0.6}
              dot={false}
              name="InBody BF%"
              connectNulls
            />
            {data.some((d) => d.calibratedBfPct !== null) && (
              <Line
                type="monotone"
                dataKey="calibratedBfPct"
                stroke={colors.accentGreen}
                strokeWidth={2}
                dot={false}
                name="Calibrated BF%"
                connectNulls
              />
            )}
            {hasDexa && (
              <Line
                type="monotone"
                dataKey="dexaBfPct"
                stroke={colors.accentAmber}
                strokeWidth={1.5}
                strokeDasharray="6 4"
                dot={{ r: 4, fill: colors.accentAmber, strokeWidth: 0 }}
                name="DEXA BF%"
                connectNulls
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Lean Body Mass */}
      <div>
        <div className="flex justify-between items-baseline mb-2">
          <span className="text-[10px] text-[#606060] font-semibold uppercase tracking-wider">Lean Body Mass</span>
        </div>
        <ResponsiveContainer width="100%" height={height}>
          <ComposedChart data={enrichedData}>
            <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
            <XAxis dataKey="date" tick={{ fill: colors.tickFill, fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
            <YAxis tick={{ fill: colors.tickFill, fontSize: 9 }} axisLine={false} tickLine={false} width={32} />
            <Tooltip contentStyle={tooltipStyle} formatter={fmtTooltip("kg")} labelFormatter={fmtLabel} />
            <Line
              type="monotone"
              dataKey="leanBodyMass"
              stroke={colors.accentPurple}
              strokeWidth={1.5}
              strokeDasharray={hasDexa ? undefined : "6 3"}
              strokeOpacity={hasDexa ? 0.4 : 0.6}
              dot={false}
              name="InBody Lean"
              connectNulls
            />
            {data.some((d) => d.calibratedLeanMass !== null) && (
              <Line
                type="monotone"
                dataKey="calibratedLeanMass"
                stroke={colors.accentPurple}
                strokeWidth={2}
                dot={false}
                name="Calibrated Lean"
                connectNulls
              />
            )}
            {hasDexa && (
              <Line
                type="monotone"
                dataKey="dexaFfmKg"
                stroke={colors.accentAmber}
                strokeWidth={1.5}
                strokeDasharray="6 4"
                dot={{ r: 4, fill: colors.accentAmber, strokeWidth: 0 }}
                name="DEXA FFM"
                connectNulls
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Legend */}
      {hasDexa && (
        <div className="flex gap-4 justify-center">
          <div className="flex items-center gap-1.5 text-[10px] text-muted">
            <div className="w-3.5 h-[3px] rounded-sm" style={{ background: colors.accentAmber }} />
            DEXA (ground truth)
          </div>
          <div className="flex items-center gap-1.5 text-[10px] text-muted">
            <div className="w-3.5 h-[3px] rounded-sm" style={{ background: colors.accentGreen }} />
            InBody
          </div>
        </div>
      )}
    </div>
  );
}
