import { api } from "./api";
import * as healthKit from "../integrations/healthKit";
import type {
  MeasurementIn,
  SyncMeasurementsResponse,
  SyncWorkoutsResponse,
  WorkoutIn,
} from "../types/ingestion";

const MEASUREMENT_BATCH_SIZE = 500;
const WORKOUT_BATCH_SIZE = 200;

function chunk<T>(items: T[], size: number): T[][] {
  const chunks: T[][] = [];
  for (let i = 0; i < items.length; i += size) chunks.push(items.slice(i, i + size));
  return chunks;
}

export interface SyncSummary {
  measurementsAccepted: number;
  measurementsDuplicate: number;
  measurementsRejected: number;
  workoutsAccepted: number;
  workoutsDuplicate: number;
  readErrors: string[];
}

const MEASUREMENT_READERS = [
  healthKit.readSteps,
  healthKit.readDistance,
  healthKit.readActiveMinutes,
  healthKit.readRestingHeartRate,
  healthKit.readHeartRateSamples,
  healthKit.readHrvSamples,
  healthKit.readVo2Max,
  healthKit.readSleepDuration,
];
const MEASUREMENT_READER_COUNT = MEASUREMENT_READERS.length;

async function readAllMeasurements(range: { startDate: string; endDate: string }) {
  const readers = MEASUREMENT_READERS;

  const results = await Promise.allSettled(readers.map((read) => read(range)));
  const measurements: MeasurementIn[] = [];
  const errors: string[] = [];

  results.forEach((result, index) => {
    if (result.status === "fulfilled") {
      measurements.push(...result.value);
    } else {
      errors.push(`${readers[index].name}: ${String(result.reason)}`);
    }
  });

  return { measurements, errors };
}

async function pushMeasurements(
  connectionId: string,
  syncType: "incremental" | "backfill",
  measurements: MeasurementIn[]
) {
  let accepted = 0;
  let duplicate = 0;
  let rejected = 0;

  // Always send at least one (possibly empty) batch: the backend records a
  // sync job and bumps last_successful_sync_at per request, so a sync that
  // legitimately found no new data still shows up as a successful sync.
  const batches = measurements.length > 0 ? chunk(measurements, MEASUREMENT_BATCH_SIZE) : [[]];
  for (const batch of batches) {
    const response = await api.post<SyncMeasurementsResponse>("/api/v1/sync/measurements", {
      connection_id: connectionId,
      sync_type: syncType,
      measurements: batch,
    });
    accepted += response.accepted_count;
    duplicate += response.duplicate_count;
    rejected += response.rejected_count;
  }

  return { accepted, duplicate, rejected };
}

async function pushWorkouts(
  connectionId: string,
  syncType: "incremental" | "backfill",
  workouts: WorkoutIn[]
) {
  let accepted = 0;
  let duplicate = 0;

  for (const batch of chunk(workouts, WORKOUT_BATCH_SIZE)) {
    if (batch.length === 0) continue;
    const response = await api.post<SyncWorkoutsResponse>("/api/v1/sync/workouts", {
      connection_id: connectionId,
      sync_type: syncType,
      workouts: batch,
    });
    accepted += response.accepted_count;
    duplicate += response.duplicate_count;
  }

  return { accepted, duplicate };
}

export async function syncAppleHealthKit(
  connectionId: string,
  syncType: "incremental" | "backfill",
  since: Date,
  until: Date = new Date()
): Promise<SyncSummary> {
  const range = { startDate: since.toISOString(), endDate: until.toISOString() };

  const { measurements, errors: measurementReadErrors } = await readAllMeasurements(range);
  if (measurementReadErrors.length === MEASUREMENT_READER_COUNT) {
    // Every HealthKit read failed — don't report this as a successful empty sync.
    throw new Error(`Couldn't read any data from Apple Health (${measurementReadErrors[0]})`);
  }

  let workouts: WorkoutIn[] = [];
  const readErrors = [...measurementReadErrors];
  try {
    workouts = await healthKit.readWorkouts(range);
  } catch (err) {
    // A failing workout read shouldn't block syncing the measurements we did get.
    readErrors.push(`readWorkouts: ${String(err)}`);
  }

  const measurementTotals = await pushMeasurements(connectionId, syncType, measurements);
  const workoutTotals = await pushWorkouts(connectionId, syncType, workouts);

  return {
    measurementsAccepted: measurementTotals.accepted,
    measurementsDuplicate: measurementTotals.duplicate,
    measurementsRejected: measurementTotals.rejected,
    workoutsAccepted: workoutTotals.accepted,
    workoutsDuplicate: workoutTotals.duplicate,
    readErrors,
  };
}
