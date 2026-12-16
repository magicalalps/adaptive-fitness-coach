export type SourcePlatform = "apple_healthkit" | "android_health_connect";

export type MeasurementType = "measured" | "estimated" | "derived";

export type MetricType =
  | "steps"
  | "distance"
  | "active_minutes"
  | "resting_heart_rate"
  | "heart_rate"
  | "hrv"
  | "vo2_max"
  | "sleep_duration";

export interface MeasurementIn {
  metric_type: MetricType;
  value: number;
  unit: string;
  source_platform: SourcePlatform;
  source_device?: string;
  measured_at: string; // ISO 8601, must include a timezone offset/Z
  original_source_id: string;
  measurement_type: MeasurementType;
  metadata?: Record<string, unknown>;
}

export type WorkoutType = "run" | "walk" | "cycle" | "strength" | "other";

export interface WorkoutIn {
  source_platform: SourcePlatform;
  original_source_id: string;
  workout_type: WorkoutType;
  start_at: string;
  end_at: string;
  duration_seconds: number;
  distance_meters?: number;
  average_heart_rate_bpm?: number;
  elevation_gain_meters?: number;
  heart_rate_zone_minutes?: Record<string, number>;
  metadata?: Record<string, unknown>;
}

export interface MeasurementResult {
  original_source_id: string;
  metric_type: MetricType;
  status: "accepted" | "updated" | "duplicate" | "rejected";
  reason: string | null;
}

export interface SyncMeasurementsResponse {
  sync_job_id: string;
  accepted_count: number;
  duplicate_count: number;
  rejected_count: number;
  results: MeasurementResult[];
}

export interface WorkoutResult {
  original_source_id: string;
  status: "accepted" | "duplicate" | "rejected";
  reason: string | null;
}

export interface SyncWorkoutsResponse {
  sync_job_id: string;
  accepted_count: number;
  duplicate_count: number;
  rejected_count: number;
  results: WorkoutResult[];
}

export interface WearableConnection {
  id: string;
  platform: SourcePlatform;
  status: "connected" | "disconnected";
  granted_scopes: string[];
  last_successful_sync_at: string | null;
  created_at: string;
}
