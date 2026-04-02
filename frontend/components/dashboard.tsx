"use client";

import type { DailySummary, DexaScan, SummaryStats } from "@/lib/types";
import StatCard from "./stat-card";
import Section from "./section";
import ActivityRings from "./activity-rings";
import DexaDashboardWidget from "./dexa/dexa-dashboard-widget";
import WeightChart from "./charts/weight-chart";
import BodyCompositionChart from "./charts/body-composition-chart";
import SurplusDeficitChart from "./charts/surplus-deficit-chart";
import IntakeChart from "./charts/intake-chart";
import EnergyChart from "./charts/energy-chart";
import WatchEnergyChart from "./charts/watch-energy-chart";
import StepsChart from "./charts/steps-chart";
import ActiveEnergyChart from "./charts/active-energy-chart";
import ExerciseChart from "./charts/exercise-chart";
import HeartRateChart from "./charts/heart-rate-chart";
import { useIsWide } from "@/lib/hooks/use-is-wide";

type DateRange = "2W" | "1M" | "2M" | "ALL";

interface Props {
  allData: DailySummary[];
  data: DailySummary[];
  stats: SummaryStats;
  dateRange: DateRange;
  setDateRange: (r: DateRange) => void;
  dexaScans?: DexaScan[];
}

const ranges: { l: string; v: DateRange }[] = [
  { l: "2W", v: "2W" },
  { l: "1M", v: "1M" },
  { l: "2M", v: "2M" },
  { l: "ALL", v: "ALL" },
];

export default function Dashboard({
  allData,
  data,
  stats,
  dateRange,
  setDateRange,
  dexaScans = [],
}: Props) {
  const wide = useIsWide();
  const weekData = allData.slice(-7);
  const latest = allData.length > 0 ? allData[allData.length - 1] : null;

  const fmtDate = (d: DailySummary): string => {
    if (d.fullDate) return d.fullDate;
    try {
      const parsed = d.date.includes("-")
        ? new Date(d.date + "T00:00:00")
        : null;
      if (parsed && !isNaN(parsed.getTime())) {
        return parsed.toLocaleDateString("en-US", {
          month: "short", day: "numeric", weekday: "short",
        });
      }
    } catch { /* fall through */ }
    return d.date;
  };

  const fmtDayLabel = (d: DailySummary): string => {
    const full = fmtDate(d);
    return full.split(",")[0] || d.date;
  };

  if (!latest) {
    return (
      <div className="max-w-[880px] mx-auto px-5 py-6">
        <h1 className="text-xl font-bold text-white font-mono mb-2">Metabolic Dashboard</h1>
        <p className="text-sm text-muted">No data available. Generate synthetic data or import a health export.</p>
      </div>
    );
  }

  const avg = (key: keyof DailySummary, n = 14) => {
    const slice = allData.slice(-n);
    const vals = slice
      .map((d) => d[key])
      .filter((v): v is number => v !== null && typeof v === "number");
    return vals.length > 0
      ? Math.round(vals.reduce((s, v) => s + v, 0) / vals.length)
      : 0;
  };

  // Compact chart heights for the wide 3-column layout
  const h = wide
    ? { weight: 140, bodyComp: 100, surplus: 110, intake: 160, energy: 150, watch: 140, trend: 80, hr: 80 }
    : { weight: 190, bodyComp: 130, surplus: 150, intake: 230, energy: 210, watch: 190, trend: 110, hr: 120 };

  /* ── Column blocks ── */

  const colBody = (
    <>
      <Section title="Weight" subtitle="Raw scale + smoothed trend (EMA β=0.1)">
        <WeightChart data={data} height={h.weight} />
      </Section>
      <Section title="Body Composition" subtitle="InBody daily readings + DEXA anchor points">
        <BodyCompositionChart data={data} dexaScans={dexaScans} height={h.bodyComp} />
      </Section>
      <Section title="Energy Surplus / Deficit" subtitle="Daily intake minus TDEE — green = deficit, red = surplus">
        <SurplusDeficitChart data={data} height={h.surplus} />
      </Section>
    </>
  );

  const colEnergy = (
    <>
      <Section
        title="Inferred Daily Intake"
        subtitle="Reconstructed from weight Δ + measured expenditure"
      >
        <IntakeChart data={data} height={h.intake} />
      </Section>
      <Section title="Energy Balance" subtitle="Engine-computed BMR + TDEE + intake">
        <EnergyChart data={data} height={h.energy} />
      </Section>
      <Section title="Apple Watch Energy" subtitle="Measured resting + active energy">
        <WatchEnergyChart data={data} height={h.watch} />
      </Section>
    </>
  );

  const colActivity = (
    <>
      <Section title="Daily Activity" subtitle="Apple Watch — last 7 days">
        <div className={
          wide
            ? "grid grid-cols-4 gap-1 mb-3"
            : "flex gap-1.5 mb-5 overflow-x-auto pb-1"
        }>
          {weekData.map((d, i) => {
            const isToday = i === weekData.length - 1;
            return (
              <div
                key={i}
                className={`text-center rounded-lg px-1 py-2 border ${
                  wide ? "" : "flex-1 min-w-[78px]"
                } ${
                  isToday
                    ? "bg-accent-green/[0.03] border-accent-green/[0.12]"
                    : "bg-white/[0.015] border-white/[0.04]"
                }`}
              >
                <div className={`text-[9px] font-semibold mb-1 ${isToday ? "text-accent-green" : "text-muted"}`}>
                  {fmtDayLabel(d)}
                </div>
                <div className="flex justify-center mb-1">
                  <ActivityRings
                    move={Math.min((d.exerciseMin ?? 0) / 60, 1)}
                    exercise={Math.min((d.steps ?? 0) / 12000, 1)}
                    stand={Math.min((d.standHours ?? 0) / 12, 1)}
                  />
                </div>
                <div className="text-[9px] leading-relaxed">
                  <div><span className="text-accent-red">{d.exerciseMin ?? 0}</span> <span className="text-muted-darkest">m</span></div>
                  <div><span className="text-accent-green">{((d.steps ?? 0) / 1000).toFixed(1)}k</span> <span className="text-muted-darkest">s</span></div>
                  <div><span className="text-accent-blue">{d.standHours ?? 0}</span> <span className="text-muted-darkest">h</span></div>
                </div>
              </div>
            );
          })}
        </div>
      </Section>

      <Section title="Activity Trends" subtitle="Steps, energy, exercise, HR">
        <div className="mb-3">
          <div className="flex justify-between items-baseline mb-1">
            <span className="text-[9px] text-[#606060] font-semibold uppercase tracking-wider">Steps</span>
            <span className="text-[9px] text-muted font-mono">{avg("steps").toLocaleString()}</span>
          </div>
          <StepsChart data={data} height={h.trend} />
        </div>
        <div className="mb-3">
          <div className="flex justify-between items-baseline mb-1">
            <span className="text-[9px] text-[#606060] font-semibold uppercase tracking-wider">Active Energy</span>
            <span className="text-[9px] text-muted font-mono">{avg("awActive")} kcal</span>
          </div>
          <ActiveEnergyChart data={data} height={h.trend} />
        </div>
        <div className="mb-3">
          <div className="flex justify-between items-baseline mb-1">
            <span className="text-[9px] text-[#606060] font-semibold uppercase tracking-wider">Exercise</span>
            <span className="text-[9px] text-muted font-mono">{avg("exerciseMin")} min</span>
          </div>
          <ExerciseChart data={data} height={h.trend} />
        </div>
        <div>
          <div className="flex justify-between items-baseline mb-1">
            <span className="text-[9px] text-[#606060] font-semibold uppercase tracking-wider">Heart Rate</span>
            <span className="text-[9px] text-muted font-mono">{avg("restingHr")} bpm</span>
          </div>
          <HeartRateChart data={data} height={h.hr} />
        </div>
      </Section>
    </>
  );

  return (
    <div className={wide ? "max-w-[1800px] mx-auto px-4 py-3" : "max-w-[880px] mx-auto px-5 py-6"}>
      {/* Header */}
      <div className={wide ? "mb-3" : "mb-6"}>
        <h1 className="text-xl font-bold text-white font-mono mb-0.5">
          Metabolic Dashboard
        </h1>
        <p className="text-[11px] text-muted-darker">
          {allData.length} days · Synced {latest ? fmtDate(latest) : "—"}
        </p>
      </div>

      {/* Summary Stats */}
      <div className={`flex gap-2 mb-3 flex-wrap ${wide ? "gap-1.5" : "gap-2.5 mb-5"}`}>
        <StatCard title="Avg Daily Intake" value={(stats.avgIntake ?? 0).toLocaleString()} unit="kcal" color="#a3e635" subtitle="14-day rolling" />
        <StatCard title="Avg TDEE" value={(stats.avgTdee ?? 0).toLocaleString()} unit="kcal" color="#60a5fa"
          subtitle={`BMR ~${latest?.bmrEstimate != null ? Math.round(latest.bmrEstimate).toLocaleString() : "—"} kcal + active`} />
        <StatCard title="Weight" value={(stats.currentWeight ?? 0).toFixed(1)} unit="kg"
          color={(stats.weightChange ?? 0) < 0 ? "#f87171" : "#a3e635"}
          subtitle={`${(stats.weightChange ?? 0) > 0 ? "+" : ""}${(stats.weightChange ?? 0).toFixed(1)} kg total`} />
        <StatCard title="Avg Steps" value={(stats.avgSteps ?? 0).toLocaleString()} unit="/day" color="#c084fc" subtitle="14-day rolling" />
        <DexaDashboardWidget scans={dexaScans} />
      </div>

      {/* Date Range Selector */}
      <div className={`flex gap-1 ${wide ? "mb-3" : "mb-4"}`}>
        {ranges.map((r) => (
          <button
            key={r.v}
            onClick={() => setDateRange(r.v)}
            className={`rounded-lg px-3.5 py-1.5 text-[11px] font-semibold font-mono cursor-pointer border transition-colors ${
              dateRange === r.v
                ? "bg-accent-green/10 text-accent-green border-accent-green/20"
                : "bg-white/[0.03] text-muted border-white/[0.05] hover:text-foreground"
            }`}
          >
            {r.l}
          </button>
        ))}
      </div>

      {/* Chart columns */}
      <div className="xl:grid xl:grid-cols-3 xl:gap-3">
        <div className="min-w-0">{colBody}</div>
        <div className="min-w-0">{colEnergy}</div>
        <div className="min-w-0">{colActivity}</div>
      </div>

      {/* Footer */}
      <div className={`text-center ${wide ? "mt-3" : "mt-6"}`}>
        <div className="text-[9px] text-muted-darkest font-mono">
          Metabolic Dashboard v0.3 · {allData.length > 0 ? `${allData.length} days` : "No data"} · Not medical advice
        </div>
      </div>
    </div>
  );
}
