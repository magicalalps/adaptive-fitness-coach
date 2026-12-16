import { api } from "./api";
import type { MetricType, SourcePlatform } from "../types/ingestion";
import type { HealthDataSummary, MeasurementRead, WorkoutRead } from "../types/healthData";

export function getHealthDataSummary(source: SourcePlatform): Promise<HealthDataSummary> {
  return api.get<HealthDataSummary>(`/api/v1/health-data/summary?source_platform=${source}`);
}

export function listMeasurements(
  source: SourcePlatform,
  metric: MetricType,
  limit = 50,
  offset = 0
): Promise<MeasurementRead[]> {
  return api.get<MeasurementRead[]>(
    `/api/v1/health-data/measurements?source_platform=${source}&metric_type=${metric}&limit=${limit}&offset=${offset}`
  );
}

export function listWorkouts(source: SourcePlatform, limit = 50, offset = 0): Promise<WorkoutRead[]> {
  return api.get<WorkoutRead[]>(
    `/api/v1/health-data/workouts?source_platform=${source}&limit=${limit}&offset=${offset}`
  );
}
