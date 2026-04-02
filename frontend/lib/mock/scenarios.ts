/** Preset scenarios for synthetic data generation. */

export interface GeneratorConfig {
  scenario: string;
  days: number;
  startDate: Date;
  startWeight: number;
  weeklyWeightChange: number;
  bmrBase: number;
  activityPattern: "sedentary" | "moderate" | "active" | "athlete";
  missingWeightPct: number;
  missingWatchPct: number;
  noiseAmplitude: number;
  seed: number;
}

export const SCENARIOS: Record<string, GeneratorConfig> = {
  quickCheck: {
    scenario: "quickCheck",
    days: 14,
    startDate: new Date(2025, 0, 1),
    startWeight: 72.5,
    weeklyWeightChange: 0.0,
    bmrBase: 1385,
    activityPattern: "moderate",
    missingWeightPct: 0.0,
    missingWatchPct: 0.0,
    noiseAmplitude: 0.6,
    seed: 42,
  },
  steadyCut: {
    scenario: "steadyCut",
    days: 60,
    startDate: new Date(2025, 0, 1),
    startWeight: 72.5,
    weeklyWeightChange: -0.5,
    bmrBase: 1385,
    activityPattern: "moderate",
    missingWeightPct: 0.05,
    missingWatchPct: 0.0,
    noiseAmplitude: 0.6,
    seed: 42,
  },
  aggressiveCut: {
    scenario: "aggressiveCut",
    days: 90,
    startDate: new Date(2025, 0, 1),
    startWeight: 72.5,
    weeklyWeightChange: -1.0,
    bmrBase: 1385,
    activityPattern: "active",
    missingWeightPct: 0.1,
    missingWatchPct: 0.0,
    noiseAmplitude: 0.6,
    seed: 42,
  },
  leanBulk: {
    scenario: "leanBulk",
    days: 90,
    startDate: new Date(2025, 0, 1),
    startWeight: 72.5,
    weeklyWeightChange: 0.25,
    bmrBase: 1385,
    activityPattern: "athlete",
    missingWeightPct: 0.05,
    missingWatchPct: 0.0,
    noiseAmplitude: 0.6,
    seed: 42,
  },
  maintenance: {
    scenario: "maintenance",
    days: 30,
    startDate: new Date(2025, 0, 1),
    startWeight: 72.5,
    weeklyWeightChange: 0.0,
    bmrBase: 1385,
    activityPattern: "moderate",
    missingWeightPct: 0.0,
    missingWatchPct: 0.0,
    noiseAmplitude: 0.6,
    seed: 42,
  },
  inconsistent: {
    scenario: "inconsistent",
    days: 60,
    startDate: new Date(2025, 0, 1),
    startWeight: 72.5,
    weeklyWeightChange: -0.3,
    bmrBase: 1385,
    activityPattern: "moderate",
    missingWeightPct: 0.3,
    missingWatchPct: 0.2,
    noiseAmplitude: 0.6,
    seed: 42,
  },
};
