/** Fetch wrapper for the MCE FastAPI backend. */

import type { DailySummary, DexaScan, SummaryStats, UserProfile } from "../types";

const BASE = "/api";

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(`${BASE}${url}`);
  if (!res.ok) throw new Error(`API error: ${res.status} ${res.statusText}`);
  return res.json() as Promise<T>;
}

export async function fetchDailySummaries(
  start?: string,
  end?: string,
  minQuality?: number,
): Promise<DailySummary[]> {
  const params = new URLSearchParams();
  if (start) params.set("start", start);
  if (end) params.set("end", end);
  if (minQuality !== undefined) params.set("min_quality", String(minQuality));
  const qs = params.toString();
  return fetchJson(`/daily-summaries${qs ? `?${qs}` : ""}`);
}

export async function fetchSummaryStats(days?: number): Promise<SummaryStats> {
  const qs = days ? `?days=${days}` : "";
  return fetchJson(`/summary-stats${qs}`);
}

export async function fetchDexaScans(): Promise<DexaScan[]> {
  return fetchJson("/dexa-scans");
}

export async function fetchUserProfile(): Promise<UserProfile> {
  return fetchJson("/user-profile");
}
