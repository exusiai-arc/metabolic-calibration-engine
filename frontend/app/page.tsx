"use client";

import Dashboard from "@/components/dashboard";
import { useDailySummary } from "@/lib/hooks/use-daily-summary";
import { useDexaScans } from "@/lib/hooks/use-dexa-scans";

export default function Home() {
  const { allData, data, stats, isLoading, error, dateRange, setDateRange } =
    useDailySummary();
  const { scans: dexaScans } = useDexaScans();

  if (isLoading) {
    return (
      <div className="max-w-[880px] mx-auto px-5 py-6">
        <div className="text-sm text-muted font-mono">Loading...</div>
      </div>
    );
  }

  return (
    <>
      {error && (
        <div className="max-w-[880px] mx-auto px-5 pt-4">
          <div className="text-xs text-accent-amber bg-accent-amber/10 border border-accent-amber/20 rounded-lg px-3 py-2">
            Using mock data — backend unavailable ({error.message})
          </div>
        </div>
      )}
      <Dashboard
        allData={allData}
        data={data}
        stats={stats}
        dateRange={dateRange}
        setDateRange={setDateRange}
        dexaScans={dexaScans}
      />
    </>
  );
}
