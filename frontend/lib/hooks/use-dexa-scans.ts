"use client";

import { useState, useEffect } from "react";
import type { DexaScan } from "../types";
import { fetchDexaScans } from "../api/client";

export function useDexaScans() {
  const [scans, setScans] = useState<DexaScan[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  async function load() {
    setIsLoading(true);
    try {
      const data = await fetchDexaScans();
      setScans(data);
    } catch (e) {
      setScans([]);
      setError(e instanceof Error ? e : new Error(String(e)));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  return { scans, isLoading, error, reload: load };
}
