/** TypeScript synthetic data generator — mirrors Python generate.py logic. */

import type { DailySummary, DexaScan } from "../types";
import type { GeneratorConfig } from "./scenarios";

/** Seeded PRNG (mulberry32). */
function mulberry32(seed: number): () => number {
  let s = seed | 0;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Box-Muller transform for gaussian noise. */
function gaussRng(rng: () => number, mean: number, std: number): number {
  const u1 = rng();
  const u2 = rng();
  const z = Math.sqrt(-2 * Math.log(u1 || 1e-10)) * Math.cos(2 * Math.PI * u2);
  return mean + std * z;
}

/** Random integer in [lo, hi] inclusive. */
function randInt(rng: () => number, lo: number, hi: number): number {
  return Math.floor(rng() * (hi - lo + 1)) + lo;
}

const ACTIVE_RANGES: Record<string, Record<string, [number, number]>> = {
  sedentary: { rest: [80, 180], normal: [80, 180], hard: [80, 180] },
  moderate: { rest: [120, 200], normal: [200, 420], hard: [350, 580] },
  active: { rest: [150, 250], normal: [350, 580], hard: [480, 680] },
  athlete: { rest: [200, 300], normal: [400, 650], hard: [500, 750] },
};

export function generateData(config: GeneratorConfig): DailySummary[] {
  const rng = mulberry32(config.seed);
  const data: DailySummary[] = [];
  const dailyChange = config.weeklyWeightChange / 7;

  // Pre-select missing days
  const allDays = Array.from({ length: config.days }, (_, i) => i);
  const shuffle = (arr: number[]): number[] => {
    const a = [...arr];
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(rng() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  };
  const missingWeight = new Set(
    shuffle(allDays).slice(0, Math.floor(config.days * config.missingWeightPct))
  );
  const missingWatch = new Set(
    shuffle(allDays).slice(0, Math.floor(config.days * config.missingWatchPct))
  );

  let wSmooth = config.startWeight;

  for (let i = 0; i < config.days; i++) {
    const d = new Date(config.startDate);
    d.setDate(d.getDate() + i);
    const dow = d.getDay(); // 0=Sun, 6=Sat
    const isRest = dow === 0;
    const isHard = dow === 2 || dow === 4;
    const dayType = isRest ? "rest" : isHard ? "hard" : "normal";

    // Weight
    const trend = dailyChange * i;
    const noise = gaussRng(rng, 0, config.noiseAmplitude);
    let wRaw: number | null = +(config.startWeight + trend + noise).toFixed(2);
    if (wRaw <= 0) wRaw = config.startWeight;
    if (missingWeight.has(i)) wRaw = null;

    // EMA smoothing
    if (wRaw !== null) {
      wSmooth = 0.1 * wRaw + 0.9 * wSmooth;
    }
    const prevSmooth = i > 0 ? (data[i - 1].wSmooth ?? wSmooth) : wSmooth;
    const deltaW = i > 0 ? wSmooth - prevSmooth : 0;

    // Activity
    const ranges = ACTIVE_RANGES[config.activityPattern];
    const [lo, hi] = ranges[dayType];

    let awActive: number | null = null;
    let awBasal: number | null = null;
    let steps: number | null = null;
    let avgHr: number | null = null;
    let restingHr: number | null = null;
    let exerciseMin: number | null = null;
    let standHours: number | null = null;
    let distanceKm: number | null = null;

    if (!missingWatch.has(i)) {
      awActive = randInt(rng, lo, hi);
      awBasal = +(config.bmrBase + gaussRng(rng, 0, 20)).toFixed(1);
      steps = isRest
        ? randInt(rng, 2000, 5000)
        : isHard
          ? randInt(rng, 10000, 15000)
          : randInt(rng, 6000, 10000);
      avgHr = isHard ? randInt(rng, 82, 97) : randInt(rng, 68, 78);
      restingHr = randInt(rng, 55, 65);
      exerciseMin = isRest ? 0 : isHard ? randInt(rng, 40, 75) : randInt(rng, 10, 30);
      standHours = randInt(rng, 6, 14);
      distanceKm = +(steps * 0.00075).toFixed(1);
    }

    // InBody body composition
    let bodyFatPct: number | null = null;
    let leanBodyMass: number | null = null;
    if (wRaw !== null) {
      const baseBf = 18.0 + dailyChange * i * 1.5;
      bodyFatPct = +Math.max(5, Math.min(40, baseBf + gaussRng(rng, 0, 2.5))).toFixed(1);
      const fatMass = wRaw * bodyFatPct / 100;
      leanBodyMass = +(wRaw - fatMass + gaussRng(rng, 0, 0.8)).toFixed(1);
    }

    const bmrEmpirical = +(config.bmrBase + 10 * (wSmooth - config.startWeight)).toFixed(0);
    const tdee = awActive !== null ? bmrEmpirical + awActive : null;
    const intakeInferred =
      tdee !== null ? +((tdee + deltaW * 7700) / 0.9).toFixed(0) : null;
    const deficit = tdee !== null && intakeInferred !== null ? +(tdee - intakeInferred).toFixed(0) : null;

    data.push({
      date: `${d.getMonth() + 1}/${d.getDate()}`,
      fullDate: d.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        weekday: "short",
      }),
      day: i + 1,
      dow,
      wRaw,
      wSmooth: +wSmooth.toFixed(2),
      deltaW: +deltaW.toFixed(4),
      bodyFatPct,
      leanBodyMass,
      calibratedBfPct: null,
      calibratedLeanMass: null,
      calibrationConfidence: null,
      awBasal,
      awActive,
      awTotal: awBasal !== null || awActive !== null
        ? +((awBasal ?? 0) + (awActive ?? 0)).toFixed(1)
        : null,
      steps,
      exerciseMin,
      standHours,
      avgHr,
      restingHr,
      distanceKm,
      bmrEstimate: bmrEmpirical,
      tdee,
      intakeInferred,
      intakeMa7d: null, // computed below
      calibrationPhase: "cold_start",
      dataQualityScore: null,
      dataQualityFlags: null,
      deficit,
      ciBandUp: intakeInferred !== null ? intakeInferred + 140 : null,
      ciBandLo: intakeInferred !== null ? intakeInferred - 140 : null,
    });
  }

  // Compute 7-day moving average for intake
  for (let i = 0; i < data.length; i++) {
    const windowStart = Math.max(0, i - 6);
    const window = data.slice(windowStart, i + 1);
    const validIntakes = window
      .map((d) => d.intakeInferred)
      .filter((v): v is number => v !== null);
    if (validIntakes.length > 0) {
      const ma = Math.round(
        validIntakes.reduce((s, v) => s + v, 0) / validIntakes.length
      );
      data[i].intakeMa7d = ma;
    }
  }

  return data;
}

export function generateMockDexaScans(data: DailySummary[]): DexaScan[] {
  if (data.length === 0) return [];
  const scans: DexaScan[] = [];
  const interval = 90;

  for (let i = 0; i < data.length; i += interval) {
    const entry = data[i];
    const w = entry.wSmooth ?? 72.5;
    const bfPct = 18.0 + (Math.random() - 0.5);
    const fatMass = +(w * bfPct / 100).toFixed(1);
    const ffm = +(w - fatMass).toFixed(1);
    const bmc = 2.5;

    // Compute actual date from data entry
    const scanDateObj = new Date(data[0].fullDate ? new Date(2025, 0, 1) : new Date());
    scanDateObj.setDate(scanDateObj.getDate() + i);
    const scanDateStr = scanDateObj.toISOString().split("T")[0];

    scans.push({
      scanDate: scanDateStr,
      fatMassKg: fatMass,
      ffmKg: ffm,
      bmcKg: bmc,
      bodyFatPct: +bfPct.toFixed(1),
      notes: null,
      intervalDays: scans.length > 0 ? interval : null,
      epsilonEffective: null,
      bmrEmpirical: null,
      partitionRatio: null,
      inbodyBfPctOnScan: null,
      inbodyLeanOnScan: null,
      bfPctOffset: null,
      leanMassOffset: null,
      inbodyMatchDate: null,
      inbodyMatchGapDays: null,
    });
  }

  return scans;
}
