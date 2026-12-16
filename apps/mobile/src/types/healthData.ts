// Mirrors backend/app/schemas/health_data.py — read-side views of synced data.
import type { MeasurementType, MetricType, SourcePlatform, WorkoutType } from "./ingestion";

export interface MetricSummary {
  metric_type: MetricType;
  unit: string;
  record_count: number;
  first_measured_at: string;
  last_measured_at: string;
  latest_value: number;
  latest_source_device: string | null;
  last_ingested_at: string | null;
}

export interface HealthDataSummary {
  source_platform: SourcePlatform;
  metrics: MetricSummary[];
  workout_count: number;
  last_workout_at: string | null;
}

export interface MeasurementRead {
  id: string;
  metric_type: MetricType;
  value: number;
  unit: string;
  source_platform: SourcePlatform;
  source_device: string | null;
  measured_at: string;
  measurement_type: MeasurementType;
}

export interface WorkoutRead {
  id: string;
  source_platform: SourcePlatform;
  workout_type: WorkoutType;
  start_at: string;
  end_at: string;
  duration_seconds: number;
  distance_meters: number | null;
  average_heart_rate_bpm: number | null;
}
