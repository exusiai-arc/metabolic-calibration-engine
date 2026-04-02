/** TypeScript interfaces matching backend schemas. */

export interface DailySummary {
  date: string;
  wRaw: number | null;
  wSmooth: number | null;
  deltaW: number | null;
  bodyFatPct: number | null;
  leanBodyMass: number | null;
  calibratedBfPct: number | null;
  calibratedLeanMass: number | null;
  calibrationConfidence: number | null;
  awBasal: number | null;
  awActive: number | null;
  awTotal: number | null;
  steps: number | null;
  exerciseMin: number | null;
  standHours: number | null;
  avgHr: number | null;
  restingHr: number | null;
  distanceKm: number | null;
  bmrEstimate: number | null;
  tdee: number | null;
  intakeInferred: number | null;
  intakeMa7d: number | null;
  calibrationPhase: string;
  dataQualityScore: number | null;
  dataQualityFlags: string | null;
  // Computed display fields (produced by mock generator; absent in real API data)
  fullDate?: string;
  day?: number;
  dow?: number;
  deficit?: number | null;
  ciBandUp?: number | null;
  ciBandLo?: number | null;
}

export interface DexaScan {
  scanDate: string;
  fatMassKg: number;
  ffmKg: number;
  bmcKg: number;
  bodyFatPct: number;
  notes: string | null;
  intervalDays: number | null;
  epsilonEffective: number | null;
  bmrEmpirical: number | null;
  partitionRatio: number | null;
  inbodyBfPctOnScan: number | null;
  inbodyLeanOnScan: number | null;
  bfPctOffset: number | null;
  leanMassOffset: number | null;
  inbodyMatchDate: string | null;
  inbodyMatchGapDays: number | null;
}

export interface UserProfile {
  sex: "male" | "female";
  dateOfBirth: string;
  heightCm: number;
  regionNs: number;
  regionUr: number;
}

/** Stats from the API may contain null values; the useDailySummary hook
 *  coerces them to 0 via ?? for safe display. */
export interface SummaryStats {
  avgIntake: number | null;
  avgTdee: number | null;
  currentWeight: number | null;
  weightChange: number | null;
  avgSteps: number | null;
  avgExerciseMin: number | null;
  avgRestingHr: number | null;
  calibrationPhase: string;
}
