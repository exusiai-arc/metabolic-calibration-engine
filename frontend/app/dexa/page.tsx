"use client";

import { useState, useEffect, useCallback } from "react";
import Section from "@/components/section";
import DexaForm from "@/components/dexa/dexa-form";
import DexaHistory from "@/components/dexa/dexa-history";
import type { DexaScan } from "@/lib/types";

export default function DexaPage() {
  const [scans, setScans] = useState<DexaScan[]>([]);
  const [loading, setLoading] = useState(true);

  const loadScans = useCallback(async () => {
    try {
      const res = await fetch("/api/dexa-scans");
      if (res.ok) {
        setScans(await res.json());
      }
    } catch {
      // Backend may not be running
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadScans(); }, [loadScans]);

  async function handleDelete(scanDate: string) {
    if (!confirm(`Delete DEXA scan from ${scanDate}?`)) return;
    try {
      const res = await fetch(`/api/dexa-scans/${scanDate}`, { method: "DELETE" });
      if (!res.ok && res.status !== 204) {
        alert(`Failed to delete scan: ${res.statusText}`);
        return;
      }
    } catch {
      alert("Network error deleting scan");
      return;
    }
    loadScans();
  }

  return (
    <div className="max-w-[880px] mx-auto px-5 py-6">
      <div className="mb-6">
        <h1 className="text-xl font-bold text-white font-mono mb-0.5">
          DEXA Scans
        </h1>
        <p className="text-[11px] text-muted-darker">
          Quarterly body composition tracking with calibration
        </p>
      </div>

      <Section title="Add New Scan" subtitle="Enter values from your DEXA report">
        <DexaForm onSuccess={loadScans} />
      </Section>

      <Section title="Scan History" subtitle="All recorded DEXA scans with derived metrics">
        {loading ? (
          <div className="text-sm text-muted font-mono">Loading...</div>
        ) : (
          <DexaHistory scans={scans} onDelete={handleDelete} />
        )}
      </Section>
    </div>
  );
}
