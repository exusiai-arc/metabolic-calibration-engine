"use client";

import { useState } from "react";

interface Props {
  onSuccess: () => void;
}

export default function DexaForm({ onSuccess }: Props) {
  const [scanDate, setScanDate] = useState(new Date().toISOString().split("T")[0]);
  const [fatMass, setFatMass] = useState("");
  const [ffm, setFfm] = useState("");
  const [bmc, setBmc] = useState("");
  const [bodyFatPct, setBodyFatPct] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setSubmitting(true);

    try {
      const fm = parseFloat(fatMass);
      const ffmVal = parseFloat(ffm);
      const bmcVal = parseFloat(bmc);
      const bfVal = parseFloat(bodyFatPct);

      if ([fm, ffmVal, bmcVal, bfVal].some(isNaN)) {
        throw new Error("All numeric fields are required");
      }

      const res = await fetch("/api/dexa-scans", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scanDate: scanDate,
          fatMassKg: fm,
          ffmKg: ffmVal,
          bmcKg: bmcVal,
          bodyFatPct: bfVal,
          notes: notes || null,
        }),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        // Pydantic 422 errors return {detail: [{msg: "..."}, ...]}
        let msg = `Error ${res.status}`;
        if (typeof data.detail === "string") {
          msg = data.detail;
        } else if (Array.isArray(data.detail) && data.detail.length > 0) {
          msg = data.detail.map((e: { msg?: string }) => e.msg ?? "").join("; ");
        }
        throw new Error(msg);
      }

      setSuccess("DEXA scan added successfully");
      setScanDate(new Date().toISOString().split("T")[0]);
      setFatMass("");
      setFfm("");
      setBmc("");
      setBodyFatPct("");
      setNotes("");
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setSubmitting(false);
    }
  }

  const inputClass =
    "bg-white/[0.03] border border-white/[0.08] rounded-lg px-3 py-2 text-sm text-foreground font-mono w-full focus:outline-none focus:border-accent-green/40";

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="text-[10px] text-muted uppercase tracking-widest font-semibold block mb-1">
            Scan Date
          </label>
          <input type="date" value={scanDate} onChange={(e) => setScanDate(e.target.value)} className={inputClass} required />
        </div>
        <div>
          <label className="text-[10px] text-muted uppercase tracking-widest font-semibold block mb-1">
            Body Fat %
          </label>
          <input type="number" step="0.1" value={bodyFatPct} onChange={(e) => setBodyFatPct(e.target.value)} className={inputClass} required placeholder="17.7" />
        </div>
        <div>
          <label className="text-[10px] text-muted uppercase tracking-widest font-semibold block mb-1">
            Fat Mass (kg)
          </label>
          <input type="number" step="0.1" value={fatMass} onChange={(e) => setFatMass(e.target.value)} className={inputClass} required placeholder="12.5" />
        </div>
        <div>
          <label className="text-[10px] text-muted uppercase tracking-widest font-semibold block mb-1">
            Fat-Free Mass (kg)
          </label>
          <input type="number" step="0.1" value={ffm} onChange={(e) => setFfm(e.target.value)} className={inputClass} required placeholder="58.2" />
        </div>
        <div>
          <label className="text-[10px] text-muted uppercase tracking-widest font-semibold block mb-1">
            BMC (kg)
          </label>
          <input type="number" step="0.1" value={bmc} onChange={(e) => setBmc(e.target.value)} className={inputClass} required placeholder="2.8" />
        </div>
        <div>
          <label className="text-[10px] text-muted uppercase tracking-widest font-semibold block mb-1">
            Notes (optional)
          </label>
          <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)} className={inputClass} placeholder="Morning, fasted" />
        </div>
      </div>

      {error && <div className="text-xs text-accent-red bg-accent-red/10 border border-accent-red/20 rounded-lg px-3 py-2">{error}</div>}
      {success && <div className="text-xs text-accent-green bg-accent-green/10 border border-accent-green/20 rounded-lg px-3 py-2">{success}</div>}

      <button
        type="submit"
        disabled={submitting}
        className="bg-accent-green/10 text-accent-green border border-accent-green/20 rounded-lg px-4 py-2 text-xs font-semibold font-mono hover:bg-accent-green/20 transition-colors disabled:opacity-50 cursor-pointer"
      >
        {submitting ? "Adding..." : "Add DEXA Scan"}
      </button>
    </form>
  );
}
