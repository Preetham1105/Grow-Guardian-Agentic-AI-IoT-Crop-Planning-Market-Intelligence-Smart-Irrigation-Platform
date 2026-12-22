/**
 * Crop Growth Stage Profiles (Soil Moisture, Temperature, Humidity & pH targets)
 * Legacy polyhouse Grow LED / DLI / lux automation removed.
 */

export type Stage = "Seedling" | "Vegetative" | "Flowering" | "Harvest";

export interface StageProfile {
  label: string;
  emoji: string;
  tempDayMin: number;
  tempDayMax: number;
  tempNightMin: number;
  tempNightMax: number;
  humidityMin: number;
  humidityMax: number;
  moistureMin: number;
  moistureTarget: number;
  phMin: number;
  phMax: number;
  durationMin: number;
  durationMax: number;
  accentColor: string;
}

export const GROWTH_STAGES: Record<Stage, StageProfile> = {
  Seedling: {
    label: "Seedling",
    emoji: "🌱",
    tempDayMin: 22,
    tempDayMax: 29,
    tempNightMin: 18,
    tempNightMax: 22,
    humidityMin: 60,
    humidityMax: 78,
    moistureMin: 48,
    moistureTarget: 68,
    phMin: 6.0,
    phMax: 7.0,
    durationMin: 21,
    durationMax: 30,
    accentColor: "leaf",
  },
  Vegetative: {
    label: "Vegetative",
    emoji: "🌿",
    tempDayMin: 21,
    tempDayMax: 31,
    tempNightMin: 18,
    tempNightMax: 23,
    humidityMin: 52,
    humidityMax: 72,
    moistureMin: 42,
    moistureTarget: 65,
    phMin: 5.8,
    phMax: 7.2,
    durationMin: 21,
    durationMax: 35,
    accentColor: "sun",
  },
  Flowering: {
    label: "Flowering",
    emoji: "🌸",
    tempDayMin: 20,
    tempDayMax: 29,
    tempNightMin: 17,
    tempNightMax: 21,
    humidityMin: 48,
    humidityMax: 65,
    moistureMin: 40,
    moistureTarget: 62,
    phMin: 5.8,
    phMax: 7.2,
    durationMin: 14,
    durationMax: 25,
    accentColor: "warning",
  },
  Harvest: {
    label: "Harvesting",
    emoji: "🍅",
    tempDayMin: 20,
    tempDayMax: 30,
    tempNightMin: 16,
    tempNightMax: 21,
    humidityMin: 45,
    humidityMax: 60,
    moistureMin: 36,
    moistureTarget: 55,
    phMin: 5.8,
    phMax: 7.3,
    durationMin: 20,
    durationMax: 45,
    accentColor: "water",
  },
};

export const STAGE_ORDER: Stage[] = ["Seedling", "Vegetative", "Flowering", "Harvest"];

const STAGE_THRESHOLDS: Record<Stage, [number, number]> = (() => {
  let accum = 0;
  const result = {} as Record<Stage, [number, number]>;
  for (const s of STAGE_ORDER) {
    const start = accum;
    accum += GROWTH_STAGES[s].durationMax;
    result[s] = [start, accum];
  }
  return result;
})();

export function stageFromDays(totalDays: number): Stage {
  for (const s of STAGE_ORDER) {
    if (totalDays <= STAGE_THRESHOLDS[s][1]) return s;
  }
  return "Harvest";
}

export function daysInStage(totalDays: number): number {
  for (const s of STAGE_ORDER) {
    const [start, end] = STAGE_THRESHOLDS[s];
    if (totalDays <= end) return Math.max(1, totalDays - start);
  }
  return totalDays - STAGE_THRESHOLDS.Harvest[0];
}

export function stageEndDay(stage: Stage): number {
  return STAGE_THRESHOLDS[stage][1];
}

export const TOTAL_GROW_DAYS = STAGE_THRESHOLDS.Harvest[1];
