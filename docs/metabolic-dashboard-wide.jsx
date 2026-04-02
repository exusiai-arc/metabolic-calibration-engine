import { useState, useMemo } from "react";
import { LineChart, Line, AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ComposedChart, ReferenceLine, Cell } from "recharts";

// ── Mock Data ──
const generateData = () => {
  const data = [];
  const startWeight = 72.5;
  const startDate = new Date(2025, 0, 1);
  let wSmooth = startWeight;

  for (let i = 0; i < 90; i++) {
    const d = new Date(startDate);
    d.setDate(d.getDate() + i);
    const dow = d.getDay();
    const noise = (Math.random() - 0.5) * 1.2;
    const trend = -0.018 * i;
    const wRaw = startWeight + trend + noise;
    wSmooth = 0.1 * wRaw + 0.9 * wSmooth;

    const isRestDay = dow === 0;
    const isHardDay = dow === 2 || dow === 4;

    const bmrEmpirical = 1385 + 10 * (wSmooth - startWeight);
    const awBasal = bmrEmpirical + Math.random() * 40 - 20; // Apple Watch resting ≈ engine BMR ± noise
    const awActive = isRestDay
      ? 120 + Math.random() * 80
      : isHardDay
      ? 480 + Math.random() * 200
      : 260 + Math.random() * 160;
    const tdee = bmrEmpirical + awActive;
    const deltaW = i > 0 ? wSmooth - (data[i - 1]?.wSmooth || wSmooth) : 0;
    const intakeInferred = (tdee + deltaW * 7850) / 0.9;

    const steps = isRestDay
      ? 2000 + Math.floor(Math.random() * 3000)
      : isHardDay
      ? 10000 + Math.floor(Math.random() * 5000)
      : 6000 + Math.floor(Math.random() * 4000);
    const restingHR = 58 + Math.floor(Math.random() * 8);
    const avgHR = isHardDay ? 82 + Math.floor(Math.random() * 15) : 68 + Math.floor(Math.random() * 10);
    const exerciseMin = isRestDay
      ? 0
      : isHardDay
      ? 40 + Math.floor(Math.random() * 35)
      : 10 + Math.floor(Math.random() * 20);
    const standHours = 6 + Math.floor(Math.random() * 8);
    const distance = +(steps * 0.00075).toFixed(1);

    data.push({
      date: `${d.getMonth() + 1}/${d.getDate()}`,
      fullDate: d.toLocaleDateString("en-US", { month: "short", day: "numeric", weekday: "short" }),
      day: i + 1,
      dow,
      wRaw: +wRaw.toFixed(2),
      wSmooth: +wSmooth.toFixed(2),
      bmrEmpirical: +bmrEmpirical.toFixed(0),
      awBasal: +awBasal.toFixed(0),
      awActive: +awActive.toFixed(0),
      awTotal: +(awBasal + awActive).toFixed(0),
      tdee: +tdee.toFixed(0),
      intakeInferred: +intakeInferred.toFixed(0),
      deficit: +(tdee - intakeInferred).toFixed(0),
      steps,
      restingHR,
      avgHR,
      exerciseMin,
      standHours,
      distance,
      ciBandUp: +(intakeInferred + 140).toFixed(0),
      ciBandLo: +(intakeInferred - 140).toFixed(0),
    });
  }
  // compute 7-day moving average for intake
  for (let i = 0; i < data.length; i++) {
    const window = data.slice(Math.max(0, i - 6), i + 1);
    data[i].intakeMA = Math.round(window.reduce((s, d) => s + d.intakeInferred, 0) / window.length);
  }
  return data;
};

const tt = {
  backgroundColor: "rgba(12, 12, 18, 0.96)",
  border: "1px solid rgba(255,255,255,0.07)",
  borderRadius: "10px",
  padding: "10px 14px",
  fontSize: "11px",
  color: "#d0d0d0",
  lineHeight: "1.6",
  backdropFilter: "blur(16px)",
  boxShadow: "0 8px 32px rgba(0,0,0,0.5)",
};

function Stat({ label, value, unit, sub, accent = "#a3e635" }) {
  return (
    <div style={{
      background: "rgba(255,255,255,0.018)",
      border: "1px solid rgba(255,255,255,0.05)",
      borderRadius: 12,
      padding: "16px 18px",
      flex: 1,
      minWidth: 140,
    }}>
      <div style={{ fontSize: 10, color: "#707070", textTransform: "uppercase", letterSpacing: "0.1em", marginBottom: 5, fontWeight: 600 }}>{label}</div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 4 }}>
        <span style={{ fontSize: 26, fontWeight: 700, color: accent, fontFamily: "'DM Mono', monospace" }}>{value}</span>
        <span style={{ fontSize: 12, color: "#555" }}>{unit}</span>
      </div>
      {sub && <div style={{ fontSize: 10, color: "#555", marginTop: 3 }}>{sub}</div>}
    </div>
  );
}

function Section({ title, subtitle, children }) {
  return (
    <div style={{
      background: "rgba(255,255,255,0.014)",
      border: "1px solid rgba(255,255,255,0.045)",
      borderRadius: 14,
      padding: "20px 22px",
      marginBottom: 18,
    }}>
      <div style={{ marginBottom: 14 }}>
        <h2 style={{ fontSize: 15, fontWeight: 600, color: "#e8e8e8", margin: 0, fontFamily: "'DM Mono', monospace" }}>{title}</h2>
        {subtitle && <p style={{ fontSize: 11, color: "#555", margin: "2px 0 0" }}>{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}

function ActivityRings({ exerciseMin, steps, standHours }) {
  const sw = 5;
  const r1 = 22, r2 = 16, r3 = 10;
  const circ = (r) => 2 * Math.PI * r;
  const pct1 = Math.min(exerciseMin / 60, 1);
  const pct2 = Math.min(steps / 12000, 1);
  const pct3 = Math.min(standHours / 12, 1);

  return (
    <svg width={52} height={52} viewBox="0 0 50 50">
      <circle cx="25" cy="25" r={r1} fill="none" stroke="rgba(248,80,80,0.15)" strokeWidth={sw} />
      <circle cx="25" cy="25" r={r1} fill="none" stroke="#f85050" strokeWidth={sw}
        strokeDasharray={`${circ(r1) * pct1} ${circ(r1)}`}
        strokeLinecap="round" transform="rotate(-90 25 25)" />
      <circle cx="25" cy="25" r={r2} fill="none" stroke="rgba(163,230,53,0.15)" strokeWidth={sw} />
      <circle cx="25" cy="25" r={r2} fill="none" stroke="#a3e635" strokeWidth={sw}
        strokeDasharray={`${circ(r2) * pct2} ${circ(r2)}`}
        strokeLinecap="round" transform="rotate(-90 25 25)" />
      <circle cx="25" cy="25" r={r3} fill="none" stroke="rgba(96,165,250,0.15)" strokeWidth={sw} />
      <circle cx="25" cy="25" r={r3} fill="none" stroke="#60a5fa" strokeWidth={sw}
        strokeDasharray={`${circ(r3) * pct3} ${circ(r3)}`}
        strokeLinecap="round" transform="rotate(-90 25 25)" />
    </svg>
  );
}

// ── Main ──
export default function Dashboard() {
  const allData = useMemo(() => generateData(), []);
  const [range, setRange] = useState(30);
  const data = allData.slice(-range);
  const latest = allData[allData.length - 1];
  const avg = (key, n = 14) => Math.round(allData.slice(-n).reduce((s, d) => s + d[key], 0) / n);
  const weightChange = (latest.wSmooth - allData[0].wSmooth).toFixed(1);
  const weekData = allData.slice(-7);
  const ranges = [{ l: "2W", v: 14 }, { l: "1M", v: 30 }, { l: "2M", v: 60 }, { l: "ALL", v: 90 }];
  const intv = Math.max(1, Math.floor(data.length / 10));

  return (
    <div style={{
      fontFamily: "'Inter', system-ui, sans-serif",
      background: "#08080d", color: "#e0e0e0",
      minHeight: "100vh", padding: "24px 20px",
      maxWidth: 1800, margin: "0 auto",
    }}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Inter:wght@400;500;600;700&display=swap');
        * { box-sizing: border-box; margin: 0; }
        ::-webkit-scrollbar { width: 5px; }
        ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.08); border-radius: 3px; }
      `}</style>

      {/* Header */}
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 20, fontWeight: 700, color: "#f4f4f4", fontFamily: "'DM Mono', monospace", marginBottom: 2 }}>
          Metabolic Dashboard
        </h1>
        <p style={{ fontSize: 11, color: "#484848" }}>
          Q1 2025 · 90 days · Synced {latest.fullDate}
        </p>
      </div>

      {/* Summary */}
      <div style={{ display: "flex", gap: 10, marginBottom: 20, flexWrap: "wrap" }}>
        <Stat label="Avg Daily Intake" value={avg("intakeInferred").toLocaleString()} unit="kcal" accent="#a3e635" sub="14-day rolling" />
        <Stat label="Avg TDEE" value={avg("tdee").toLocaleString()} unit="kcal" accent="#60a5fa" sub={`BMR ~${latest.bmrEmpirical} + active`} />
        <Stat label="Weight" value={latest.wSmooth.toFixed(1)} unit="kg" accent={parseFloat(weightChange) < 0 ? "#f87171" : "#a3e635"} sub={`${weightChange} kg total`} />
        <Stat label="Avg Steps" value={avg("steps").toLocaleString()} unit="/day" accent="#c084fc" sub="14-day rolling" />
      </div>

      {/* Range */}
      <div style={{ display: "flex", gap: 4, marginBottom: 18 }}>
        {ranges.map((r) => (
          <button key={r.v} onClick={() => setRange(r.v)} style={{
            background: range === r.v ? "rgba(163,230,53,0.1)" : "rgba(255,255,255,0.03)",
            color: range === r.v ? "#a3e635" : "#666",
            border: `1px solid ${range === r.v ? "rgba(163,230,53,0.2)" : "rgba(255,255,255,0.05)"}`,
            borderRadius: 8, padding: "6px 14px", fontSize: 11, fontWeight: 600,
            cursor: "pointer", fontFamily: "'DM Mono', monospace",
          }}>{r.l}</button>
        ))}
      </div>

      {/* ── 3-Column Grid (wide screens) ── */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 16 }}>

      {/* ── Column 1: Body ── */}
      <div>
      <Section title="Weight" subtitle="Raw scale + smoothed trend (EMA β=0.1)">
        <ResponsiveContainer width="100%" height={190}>
          <ComposedChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
            <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 9 }} interval={intv} axisLine={false} tickLine={false} />
            <YAxis domain={["dataMin - 0.4", "dataMax + 0.4"]} tick={{ fill: "#555", fontSize: 10 }} axisLine={false} tickLine={false} width={36} />
            <Tooltip contentStyle={tt} formatter={(v, n) => [`${typeof v === "number" ? parseFloat(v.toFixed(2)) : v} kg`, n]} labelFormatter={(l) => { try { const d = new Date(l); return isNaN(d) ? l : d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }); } catch { return l; } }} />
            <Line type="monotone" dataKey="wRaw" stroke="none" dot={{ r: 2, fill: "rgba(255,255,255,0.13)", strokeWidth: 0 }} name="Raw" />
            <Line type="monotone" dataKey="wSmooth" stroke="#a3e635" strokeWidth={2.5} dot={false} name="Smoothed" />
          </ComposedChart>
        </ResponsiveContainer>
      </Section>

      {/* ── Body Composition ──
        Not in original mock — see frontend/components/charts/body-composition-chart.tsx
        Three-layer chart: InBody daily (solid/dashed green), calibrated (solid green),
        DEXA ground truth (dashed amber line with dots, strokeDasharray="6 4", color="#f59e0b").
        Two sub-charts stacked: Body Fat % and Lean Body Mass (kg).
        Legend: "DEXA (ground truth)" amber + "InBody" green. */}

      {/* ── Energy Surplus / Deficit ── */}
      <Section title="Energy Surplus / Deficit" subtitle="Daily intake minus TDEE — green = deficit, red = surplus">
        <div style={{ fontSize: 9, color: "#555", fontFamily: "'DM Mono', monospace", marginLeft: 2, marginBottom: -2 }}>kcal</div>
        <ResponsiveContainer width="100%" height={110}>
          <BarChart data={data.map(d => ({ ...d, surplus: d.intakeInferred - d.tdee }))} barSize={range > 60 ? 3 : range > 30 ? 5 : range > 14 ? 8 : 14}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
            <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
            <YAxis tick={{ fill: "#555", fontSize: 9 }} axisLine={false} tickLine={false} width={40} />
            <Tooltip contentStyle={tt} formatter={(v) => [`${typeof v === "number" ? (v >= 0 ? "+" : "") + Math.round(v).toLocaleString() : v} kcal`, v >= 0 ? "Surplus" : "Deficit"]} />
            <ReferenceLine y={0} stroke="rgba(255,255,255,0.15)" strokeWidth={1} />
            <Bar dataKey="surplus" radius={[2, 2, 2, 2]} name="Surplus / Deficit">
              {data.map((d, i) => (
                <Cell key={i} fill={
                  (d.intakeInferred - d.tdee) >= 0
                    ? "rgba(248,113,113,0.45)"
                    : "rgba(163,230,53,0.35)"
                } />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
        <div style={{ display: "flex", gap: 16, marginTop: 6, justifyContent: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 9, color: "#666" }}>
            <div style={{ width: 10, height: 10, background: "rgba(163,230,53,0.35)", borderRadius: 2 }} />Deficit
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 9, color: "#666" }}>
            <div style={{ width: 10, height: 10, background: "rgba(248,113,113,0.45)", borderRadius: 2 }} />Surplus
          </div>
        </div>
      </Section>

      </div>{/* end Column 1 */}

      {/* ── Column 2: Energy ── */}
      <div>
      {/* ── Inferred Intake ── */}
      <Section title="Inferred Daily Intake" subtitle="Reconstructed from weight Δ + measured expenditure — no food log required">
        <div style={{ fontSize: 9, color: "#555", fontFamily: "'DM Mono', monospace", marginLeft: 2, marginBottom: -2 }}>kcal</div>
        <ResponsiveContainer width="100%" height={230}>
          <ComposedChart data={data} barSize={range > 60 ? 3 : range > 30 ? 5 : range > 14 ? 8 : 14}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
            <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 9 }} interval={intv} axisLine={false} tickLine={false} />
            <YAxis domain={[0, "auto"]} tick={{ fill: "#555", fontSize: 10 }} axisLine={false} tickLine={false} width={36} />
            <Tooltip contentStyle={tt} formatter={(v, n) => [`${typeof v === "number" ? Math.round(v).toLocaleString() : v} kcal`, n]} labelFormatter={(l) => { try { const d = new Date(l); return isNaN(d) ? l : d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }); } catch { return l; } }} />
            <Bar dataKey="intakeInferred" radius={[2, 2, 0, 0]} name="Daily Intake">
              {data.map((d, i) => (
                <Cell key={i} fill={
                  d.intakeInferred > d.tdee
                    ? "rgba(248,113,113,0.35)"
                    : "rgba(163,230,53,0.25)"
                } />
              ))}
            </Bar>
            <Line type="monotone" dataKey="intakeMA" stroke="#a3e635" strokeWidth={2.5} dot={false} name="7-Day Moving Avg" />
            <ReferenceLine y={avg("intakeInferred")} stroke="rgba(163,230,53,0.2)" strokeDasharray="6 4"
              label={{ value: `${avg("intakeInferred")} avg`, fill: "rgba(163,230,53,0.4)", fontSize: 9, position: "right" }} />
          </ComposedChart>
        </ResponsiveContainer>
        <div style={{ display: "flex", gap: 16, marginTop: 8, justifyContent: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, color: "#666" }}>
            <div style={{ width: 10, height: 10, background: "rgba(163,230,53,0.25)", borderRadius: 2 }} />Deficit day
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, color: "#666" }}>
            <div style={{ width: 10, height: 10, background: "rgba(248,113,113,0.35)", borderRadius: 2 }} />Surplus day
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, color: "#666" }}>
            <div style={{ width: 14, height: 3, background: "#a3e635", borderRadius: 2 }} />7-day MA
          </div>
        </div>
      </Section>

      {/* ── Energy Balance (engine model) ── */}
      <Section title="Energy Balance" subtitle="Engine-computed BMR + inferred TDEE + intake">
        <div style={{ fontSize: 9, color: "#555", fontFamily: "'DM Mono', monospace", marginLeft: 2, marginBottom: -2 }}>kcal</div>
        <ResponsiveContainer width="100%" height={210}>
          <ComposedChart data={data}>
            <defs>
              <linearGradient id="bmrG" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#c084fc" stopOpacity={0.25} />
                <stop offset="100%" stopColor="#c084fc" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
            <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 9 }} interval={intv} axisLine={false} tickLine={false} />
            <YAxis domain={[0, "auto"]} tick={{ fill: "#555", fontSize: 10 }} axisLine={false} tickLine={false} width={40} />
            <Tooltip contentStyle={tt} formatter={(v, n) => [`${typeof v === "number" ? Math.round(v).toLocaleString() : v} kcal`, n]} />
            <Area type="monotone" dataKey="bmrEmpirical" fill="url(#bmrG)" stroke="#c084fc" strokeWidth={1} name="BMR" />
            <Line type="monotone" dataKey="tdee" stroke="#f87171" strokeWidth={1.5} dot={false} strokeDasharray="6 3" name="TDEE" />
            <Line type="monotone" dataKey="intakeInferred" stroke="#a3e635" strokeWidth={1.5} dot={false} name="Intake" />
          </ComposedChart>
        </ResponsiveContainer>
        <div style={{ display: "flex", gap: 16, marginTop: 8, justifyContent: "center" }}>
          {[{ c: "#c084fc", l: "BMR" }, { c: "#f87171", l: "TDEE (BMR + active)" }, { c: "#a3e635", l: "Inferred Intake" }].map((p, i) => (
            <div key={i} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, color: "#666" }}>
              <div style={{ width: 14, height: 3, background: p.c, borderRadius: 2 }} />{p.l}
            </div>
          ))}
        </div>
      </Section>

      {/* ── Apple Watch Measured Energy ── */}
      <Section title="Apple Watch Energy" subtitle="Measured resting + active energy from Apple Watch">
        <div style={{ fontSize: 9, color: "#555", fontFamily: "'DM Mono', monospace", marginLeft: 2, marginBottom: -2 }}>kcal</div>
        <ResponsiveContainer width="100%" height={190}>
          <AreaChart data={data}>
            <defs>
              <linearGradient id="awBasalG" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#a78bfa" stopOpacity={0.25} />
                <stop offset="100%" stopColor="#a78bfa" stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="awActiveG" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#60a5fa" stopOpacity={0.25} />
                <stop offset="100%" stopColor="#60a5fa" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
            <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 9 }} interval={intv} axisLine={false} tickLine={false} />
            <YAxis domain={[0, "auto"]} tick={{ fill: "#555", fontSize: 10 }} axisLine={false} tickLine={false} width={40} />
            <Tooltip contentStyle={tt} formatter={(v, n) => [`${typeof v === "number" ? Math.round(v).toLocaleString() : v} kcal`, n]} />
            <Area type="monotone" dataKey="awBasal" stackId="1" fill="url(#awBasalG)" stroke="#a78bfa" strokeWidth={1} name="Resting" />
            <Area type="monotone" dataKey="awActive" stackId="1" fill="url(#awActiveG)" stroke="#60a5fa" strokeWidth={1} name="Active" />
            <Line type="monotone" dataKey="awTotal" stroke="#94a3b8" strokeWidth={1.5} dot={false} strokeDasharray="6 3" name="Total" />
          </AreaChart>
        </ResponsiveContainer>
        <div style={{ display: "flex", gap: 16, marginTop: 8, justifyContent: "center" }}>
          {[{ c: "#a78bfa", l: "Resting (basal)" }, { c: "#60a5fa", l: "Active" }, { c: "#94a3b8", l: "Total" }].map((p, i) => (
            <div key={i} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, color: "#666" }}>
              <div style={{ width: 14, height: 3, background: p.c, borderRadius: 2 }} />{p.l}
            </div>
          ))}
        </div>
      </Section>

      </div>{/* end Column 2 */}

      {/* ── Column 3: Activity ── */}
      <div>
      {/* ── Daily Activity (Apple Watch) ── */}
      <Section title="Daily Activity" subtitle="Apple Watch — last 7 days at a glance">
        <div style={{ display: "flex", gap: 6, marginBottom: 20, overflowX: "auto", paddingBottom: 4 }}>
          {weekData.map((d, i) => (
            <div key={i} style={{
              flex: 1, minWidth: 78, textAlign: "center",
              background: i === 6 ? "rgba(163,230,53,0.03)" : "rgba(255,255,255,0.015)",
              borderRadius: 10, padding: "12px 6px",
              border: i === 6 ? "1px solid rgba(163,230,53,0.12)" : "1px solid rgba(255,255,255,0.04)",
            }}>
              <div style={{ fontSize: 10, color: i === 6 ? "#a3e635" : "#666", fontWeight: 600, marginBottom: 8 }}>
                {d.fullDate.split(",")[0]}
              </div>
              <div style={{ display: "flex", justifyContent: "center", marginBottom: 8 }}>
                <ActivityRings exerciseMin={d.exerciseMin} steps={d.steps} standHours={d.standHours} />
              </div>
              <div style={{ fontSize: 10, color: "#888", lineHeight: 1.7 }}>
                <div><span style={{ color: "#f85050" }}>{d.exerciseMin}</span> <span style={{ color: "#4a4a4a" }}>min</span></div>
                <div><span style={{ color: "#a3e635" }}>{(d.steps / 1000).toFixed(1)}k</span> <span style={{ color: "#4a4a4a" }}>steps</span></div>
                <div><span style={{ color: "#60a5fa" }}>{d.standHours}</span> <span style={{ color: "#4a4a4a" }}>hrs</span></div>
              </div>
            </div>
          ))}
        </div>
      </Section>

      {/* ── Activity Trends ── */}
      <Section title="Activity Trends" subtitle="Steps, active energy, exercise, and heart rate over selected range">
        {/* Steps */}
        <div style={{ marginBottom: 20 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 }}>
            <span style={{ fontSize: 10, color: "#606060", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.08em" }}>Steps</span>
            <span style={{ fontSize: 10, color: "#555", fontFamily: "'DM Mono', monospace" }}>{avg("steps").toLocaleString()} avg</span>
          </div>
          <ResponsiveContainer width="100%" height={110}>
            <BarChart data={data} barSize={range > 30 ? 4 : range > 14 ? 7 : 12}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
              <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
              <YAxis domain={[0, "auto"]} tick={{ fill: "#555", fontSize: 9 }} axisLine={false} tickLine={false} width={32} />
              <Tooltip contentStyle={tt} formatter={(v) => [`${typeof v === "number" ? v.toLocaleString() : v} steps`]} labelFormatter={(l) => { try { const d = new Date(l); return isNaN(d) ? l : d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }); } catch { return l; } }} />
              <ReferenceLine y={10000} stroke="rgba(163,230,53,0.15)" strokeDasharray="4 4" />
              <Bar dataKey="steps" radius={[2, 2, 0, 0]} name="Steps">
                {data.map((d, i) => (
                  <Cell key={i} fill={d.steps >= 10000 ? "#a3e635" : d.steps >= 6000 ? "rgba(163,230,53,0.35)" : "rgba(163,230,53,0.12)"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Active Energy */}
        <div style={{ marginBottom: 20 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 }}>
            <span style={{ fontSize: 10, color: "#606060", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.08em" }}>Active Energy</span>
            <span style={{ fontSize: 10, color: "#555", fontFamily: "'DM Mono', monospace" }}>{avg("awActive")} kcal avg</span>
          </div>
          <div style={{ fontSize: 8, color: "#555", fontFamily: "'DM Mono', monospace", marginLeft: 2, marginBottom: -2 }}>kcal</div>
          <ResponsiveContainer width="100%" height={110}>
            <BarChart data={data} barSize={range > 30 ? 4 : range > 14 ? 7 : 12}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
              <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
              <YAxis domain={[0, "auto"]} tick={{ fill: "#555", fontSize: 9 }} axisLine={false} tickLine={false} width={32} />
              <Tooltip contentStyle={tt} formatter={(v) => [`${typeof v === "number" ? Math.round(v).toLocaleString() : v} kcal`]} labelFormatter={(l) => { try { const d = new Date(l); return isNaN(d) ? l : d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }); } catch { return l; } }} />
              <Bar dataKey="awActive" radius={[2, 2, 0, 0]} name="Active kcal">
                {data.map((d, i) => (
                  <Cell key={i} fill={d.awActive >= 500 ? "#60a5fa" : d.awActive >= 300 ? "rgba(96,165,250,0.4)" : "rgba(96,165,250,0.12)"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Exercise Minutes */}
        <div style={{ marginBottom: 20 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 }}>
            <span style={{ fontSize: 10, color: "#606060", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.08em" }}>Exercise</span>
            <span style={{ fontSize: 10, color: "#555", fontFamily: "'DM Mono', monospace" }}>{avg("exerciseMin")} min avg</span>
          </div>
          <ResponsiveContainer width="100%" height={110}>
            <BarChart data={data} barSize={range > 30 ? 4 : range > 14 ? 7 : 12}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
              <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
              <YAxis domain={[0, "auto"]} tick={{ fill: "#555", fontSize: 9 }} axisLine={false} tickLine={false} width={32} />
              <Tooltip contentStyle={tt} formatter={(v) => [`${v} min`]} labelFormatter={(l) => { try { const d = new Date(l); return isNaN(d) ? l : d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }); } catch { return l; } }} />
              <ReferenceLine y={30} stroke="rgba(248,80,80,0.15)" strokeDasharray="4 4" />
              <Bar dataKey="exerciseMin" radius={[2, 2, 0, 0]} name="Exercise min">
                {data.map((d, i) => (
                  <Cell key={i} fill={d.exerciseMin >= 45 ? "#f85050" : d.exerciseMin >= 20 ? "rgba(248,80,80,0.4)" : "rgba(248,80,80,0.12)"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Heart Rate */}
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 }}>
            <span style={{ fontSize: 10, color: "#606060", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.08em" }}>Heart Rate</span>
            <span style={{ fontSize: 10, color: "#555", fontFamily: "'DM Mono', monospace" }}>resting {avg("restingHR")} bpm</span>
          </div>
          <ResponsiveContainer width="100%" height={120}>
            <ComposedChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.03)" />
              <XAxis dataKey="date" tick={{ fill: "#555", fontSize: 8 }} interval={intv} axisLine={false} tickLine={false} />
              <YAxis domain={[50, 110]} tick={{ fill: "#555", fontSize: 9 }} axisLine={false} tickLine={false} width={32} />
              <Tooltip contentStyle={tt} formatter={(v, n) => [`${v} bpm`, n]} labelFormatter={(l) => { try { const d = new Date(l); return isNaN(d) ? l : d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }); } catch { return l; } }} />
              <Area type="monotone" dataKey="avgHR" fill="rgba(248,80,80,0.05)" stroke="none" name="Avg HR" />
              <Line type="monotone" dataKey="avgHR" stroke="#f87171" strokeWidth={1.5} dot={false} name="Avg HR" />
              <Line type="monotone" dataKey="restingHR" stroke="rgba(248,113,113,0.3)" strokeWidth={1} dot={false} strokeDasharray="4 3" name="Resting HR" />
            </ComposedChart>
          </ResponsiveContainer>
          <div style={{ display: "flex", gap: 14, marginTop: 6, justifyContent: "center" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, color: "#666" }}>
              <div style={{ width: 14, height: 2, background: "#f87171", borderRadius: 2 }} />Average HR
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, color: "#666" }}>
              <div style={{ width: 14, height: 2, background: "rgba(248,113,113,0.35)", borderRadius: 2 }} />Resting HR
            </div>
          </div>
        </div>
      </Section>

      </div>{/* end Column 3 */}
      </div>{/* end 3-column grid */}

      {/* Footer */}
      <div style={{ marginTop: 24, textAlign: "center" }}>
        <div style={{ fontSize: 9, color: "#2a2a2a", fontFamily: "'DM Mono', monospace" }}>
          Metabolic Dashboard v0.3 · Wide layout · Simulated data · Not medical advice
        </div>
      </div>
    </div>
  );
}
