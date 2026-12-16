/**
 * Apple HealthKit integration (Milestone 2).
 *
 * Wraps `@kingstinct/react-native-healthkit` (Nitro / New Architecture
 * native module) and maps its results onto the backend's normalized
 * MeasurementIn/WorkoutIn shapes (see docs/DATA_DICTIONARY.md). Date
 * bucketing lives in ./healthKitBucketing (pure, unit-tested).
 *
 * Replaced `react-native-health` (last released Oct 2024), which does
 * not compile against React Native 0.88 — see docs/PROJECT_STATUS.md.
 *
 * Library behaviours relied on (confirmed in its native source, v16.2 —
 * re-check on upgrade):
 *   - Workout `totalDistance` is serialized in meters and `duration` in
 *     seconds (ios/WorkoutProxy.swift).
 *   - queryStatisticsCollectionForQuantity takes calendar
 *     IntervalComponents; `{ day: 1 }` anchored at local midnight gives
 *     DST-correct local-day buckets, and HealthKit's statistics query
 *     de-duplicates overlapping sources (e.g. iPhone + Watch steps).
 */
import {
  isHealthDataAvailableAsync,
  queryCategorySamples,
  queryQuantitySamples,
  queryStatisticsCollectionForQuantity,
  queryWorkoutSamples,
  requestAuthorization as hkRequestAuthorization,
  WorkoutActivityType,
} from "@kingstinct/react-native-healthkit";
import type { QuantityTypeIdentifier } from "@kingstinct/react-native-healthkit";

import type { MeasurementIn, MetricType, WorkoutIn, WorkoutType } from "../types/ingestion";
import {
  expandToLocalDayStart,
  expandToSleepNightStart,
  localDayStart,
  sleepDurationByNight,
  sumIntoLocalDays,
} from "./healthKitBucketing";

const READ_TYPES = [
  "HKQuantityTypeIdentifierStepCount",
  "HKQuantityTypeIdentifierDistanceWalkingRunning",
  "HKQuantityTypeIdentifierAppleExerciseTime",
  "HKQuantityTypeIdentifierRestingHeartRate",
  "HKQuantityTypeIdentifierHeartRate",
  "HKQuantityTypeIdentifierHeartRateVariabilitySDNN",
  "HKQuantityTypeIdentifierVO2Max",
  "HKCategoryTypeIdentifierSleepAnalysis",
  "HKWorkoutTypeIdentifier",
] as const;

/** Fetch every sample in range (non-positive limit = no limit). */
const NO_LIMIT = 0;

export function isHealthKitAvailable(): Promise<boolean> {
  return isHealthDataAvailableAsync();
}

export async function requestAuthorization(): Promise<void> {
  // Read-only: this app never writes to Health. Note HealthKit does not
  // reveal whether *read* access was granted — denied types simply return
  // no data, which the readers below treat as "no data".
  await hkRequestAuthorization({ toRead: READ_TYPES });
}

interface DateRange {
  startDate: string; // ISO 8601
  endDate: string;
}

function dateFilter(range: DateRange) {
  return { date: { startDate: new Date(range.startDate), endDate: new Date(range.endDate) } };
}

/** One cumulative-sum bucket per local calendar day. */
async function readDailySum(
  identifier: QuantityTypeIdentifier,
  hkUnit: string,
  metric_type: MetricType,
  unit: string,
  range: DateRange
): Promise<MeasurementIn[]> {
  const widened = expandToLocalDayStart(range);
  const buckets = await queryStatisticsCollectionForQuantity(
    identifier,
    ["cumulativeSum"],
    localDayStart(new Date(widened.startDate)),
    { day: 1 },
    { filter: dateFilter(widened), unit: hkUnit }
  );
  return sumIntoLocalDays(
    buckets
      .filter((b) => b.startDate && b.sumQuantity)
      .map((b) => ({ value: b.sumQuantity!.quantity, startDate: b.startDate!.toISOString() })),
    metric_type,
    unit
  );
}

export function readSteps(range: DateRange) {
  return readDailySum("HKQuantityTypeIdentifierStepCount", "count", "steps", "count", range);
}

export function readDistance(range: DateRange) {
  return readDailySum("HKQuantityTypeIdentifierDistanceWalkingRunning", "m", "distance", "meter", range);
}

export function readActiveMinutes(range: DateRange) {
  return readDailySum("HKQuantityTypeIdentifierAppleExerciseTime", "min", "active_minutes", "minute", range);
}

async function readPointSamples(
  identifier: QuantityTypeIdentifier,
  hkUnit: string,
  metric_type: MetricType,
  unit: string,
  measurement_type: MeasurementIn["measurement_type"],
  range: DateRange
): Promise<MeasurementIn[]> {
  const samples = await queryQuantitySamples(identifier, {
    filter: dateFilter(range),
    limit: NO_LIMIT,
    unit: hkUnit,
  });
  return samples.map((s) => ({
    metric_type,
    value: s.quantity,
    unit,
    source_platform: "apple_healthkit",
    measured_at: s.startDate.toISOString(),
    original_source_id: s.uuid,
    measurement_type,
  }));
}

export function readRestingHeartRate(range: DateRange) {
  return readPointSamples(
    "HKQuantityTypeIdentifierRestingHeartRate", "count/min", "resting_heart_rate", "bpm", "measured", range
  );
}

export function readHeartRateSamples(range: DateRange) {
  return readPointSamples("HKQuantityTypeIdentifierHeartRate", "count/min", "heart_rate", "bpm", "measured", range);
}

export function readHrvSamples(range: DateRange) {
  // Requested directly in ms — the canonical unit in docs/DATA_DICTIONARY.md.
  return readPointSamples("HKQuantityTypeIdentifierHeartRateVariabilitySDNN", "ms", "hrv", "ms", "measured", range);
}

export function readVo2Max(range: DateRange) {
  return readPointSamples("HKQuantityTypeIdentifierVO2Max", "ml/(kg*min)", "vo2_max", "ml/kg/min", "estimated", range);
}

/**
 * HealthKit models sleep as a series of stage intervals, not one row per
 * night. These are grouped into local noon-to-noon "nights" and the
 * union of asleep intervals is summed into one sleep_duration per night
 * (see healthKitBucketing.sleepDurationByNight). Stage-level detail is
 * dropped — a sleep_sessions table with stage breakdown is deferred to
 * Milestone 3 (docs/DATABASE_DESIGN.md Milestone 2 addendum).
 */
export async function readSleepDuration(range: DateRange): Promise<MeasurementIn[]> {
  const samples = await queryCategorySamples("HKCategoryTypeIdentifierSleepAnalysis", {
    filter: dateFilter(expandToSleepNightStart(range)),
    limit: NO_LIMIT,
  });
  return sleepDurationByNight(
    samples.map((s) => ({
      value: Number(s.value),
      startDate: s.startDate.toISOString(),
      endDate: s.endDate.toISOString(),
    }))
  );
}

function mapActivityType(type: WorkoutActivityType): WorkoutType {
  switch (type) {
    case WorkoutActivityType.running:
      return "run";
    case WorkoutActivityType.walking:
    case WorkoutActivityType.hiking:
      return "walk";
    case WorkoutActivityType.cycling:
      return "cycle";
    case WorkoutActivityType.traditionalStrengthTraining:
    case WorkoutActivityType.functionalStrengthTraining:
      return "strength";
    default:
      return "other";
  }
}

async function averageHeartRateDuring(start: Date, end: Date): Promise<number | undefined> {
  const samples = await readHeartRateSamples({ startDate: start.toISOString(), endDate: end.toISOString() });
  if (samples.length === 0) return undefined;
  const total = samples.reduce((sum, s) => sum + s.value, 0);
  return Math.round(total / samples.length);
}

export async function readWorkouts(range: DateRange): Promise<WorkoutIn[]> {
  const items = await queryWorkoutSamples({ filter: dateFilter(range), limit: NO_LIMIT });

  const workouts: WorkoutIn[] = [];
  for (const w of items) {
    const distance = w.totalDistance?.quantity; // meters (see file header)
    workouts.push({
      source_platform: "apple_healthkit",
      original_source_id: w.uuid,
      workout_type: mapActivityType(w.workoutActivityType),
      start_at: w.startDate.toISOString(),
      end_at: w.endDate.toISOString(),
      duration_seconds: Math.round(w.duration.quantity), // seconds (see file header)
      distance_meters: distance && distance > 0 ? Math.round(distance * 10) / 10 : undefined,
      average_heart_rate_bpm: await averageHeartRateDuring(w.startDate, w.endDate),
    });
  }
  return workouts;
}
