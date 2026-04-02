/** Shared Recharts tooltip style and formatters. */

import type { ValueType, NameType } from "recharts/types/component/DefaultTooltipContent";

/** Format a number to at most 2 decimal places with locale grouping. */
export function fmtNum(v: number): string {
  if (Number.isInteger(v)) return v.toLocaleString();
  return parseFloat(v.toFixed(2)).toLocaleString(undefined, {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
}

/** Type-safe tooltip formatter helper — values capped to ≤2 decimals. */
export function fmtTooltip(unit: string) {
  return (value: ValueType | undefined, name: NameType | undefined) => {
    if (value == null) return [`— ${unit}`, name ?? ""] as [string, string];
    const num = typeof value === "number" ? value : Number(value);
    if (isNaN(num)) return [`— ${unit}`, name ?? ""] as [string, string];
    return [`${fmtNum(num)} ${unit}`, name ?? ""] as [string, string];
  };
}

/** Format a date label (YYYY-MM-DD) into readable form.
 *  Accepts ReactNode (from Recharts labelFormatter) — coerces to string. */
export function fmtLabel(label: unknown): string {
  const s = String(label ?? "");
  try {
    const d = new Date(s + "T00:00:00");
    if (!isNaN(d.getTime())) {
      return d.toLocaleDateString("en-US", {
        weekday: "short",
        month: "short",
        day: "numeric",
      });
    }
  } catch {
    /* fall through */
  }
  return s;
}

export const tooltipStyle: React.CSSProperties = {
  backgroundColor: "rgba(12, 12, 18, 0.96)",
  border: "1px solid rgba(255,255,255,0.07)",
  borderRadius: 10,
  padding: "10px 14px",
  fontSize: 11,
  color: "#d0d0d0",
  lineHeight: 1.6,
  backdropFilter: "blur(16px)",
  boxShadow: "0 8px 32px rgba(0,0,0,0.5)",
};
