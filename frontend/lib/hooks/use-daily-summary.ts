"use client";

import { useState, useEffect, useMemo } from "react";
import type { DailySummary, SummaryStats } from "../types";
import { fetchDailySummaries } from "../api/client";
import { generateData } from "../mock/generate-data";
import { SCENARIOS } from "../mock/scenarios";

type DateRange = "2W" | "1M" | "2M" | "ALL";

const RANGE_DAYS: Record<DateRange, number> = {
  "2W": 14,
  "1M": 30,
  "2M": 60,
  ALL: 9999,
};

const useMock = process.env.NEXT_PUBLIC_USE_MOCK === "true";

export function useDailySummary(scenario = "steadyCut") {
  const [allData, setAllData] = useState<DailySummary[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const [dateRange, setDateRange] = useState<DateRange>("1M");

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setIsLoading(true);
      setError(null);
      try {
        if (useMock) {
          const config = SCENARIOS[scenario] ?? SCENARIOS.steadyCut;
          const data = generateData(config);
          if (!cancelled) setAllData(data);
        } else {
          const data = await fetchDailySummaries();
          if (!cancelled) setAllData(data);
        }
      } catch (e) {
        // Fallback to mock on failure
        const config = SCENARIOS[scenario] ?? SCENARIOS.steadyCut;
        const data = generateData(config);
        if (!cancelled) {
          setAllData(data);
          setError(e instanceof Error ? e : new Error(String(e)));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    load();
    return () => { cancelled = true; };
  }, [scenario]);

  const data = useMemo(() => {
    const n = RANGE_DAYS[dateRange];
    return allData.slice(-n);
  }, [allData, dateRange]);

  const stats: SummaryStats = useMemo(() => {
    const recent = allData.slice(-14);
    const avg = (key: keyof DailySummary, arr: DailySummary[] = recent): number | null => {
      const vals = arr.map((d) => d[key]).filter((v): v is number => v !== null && typeof v === "number");
      return vals.length > 0 ? vals.reduce((s, v) => s + v, 0) / vals.length : null;
    };
    const weights = allData.filter((d) => d.wSmooth !== null).map((d) => d.wSmooth!);
    const currentWeight = weights.length > 0 ? weights[weights.length - 1] : null;
    const firstWeight = weights.length > 0 ? weights[0] : null;

    return {
      avgIntake: Math.round(avg("intakeInferred") ?? 0),
      avgTdee: Math.round(avg("tdee") ?? 0),
      currentWeight: currentWeight ?? 0,
      weightChange: currentWeight !== null && firstWeight !== null
        ? +(currentWeight - firstWeight).toFixed(1)
        : 0,
      avgSteps: Math.round(avg("steps") ?? 0),
      avgExerciseMin: Math.round(avg("exerciseMin") ?? 0),
      avgRestingHr: Math.round(avg("restingHr") ?? 0),
      calibrationPhase: allData[allData.length - 1]?.calibrationPhase ?? "cold_start",
    };
  }, [allData]);

  return { allData, data, stats, isLoading, error, dateRange, setDateRange };
}
