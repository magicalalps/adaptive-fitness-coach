// Mirrors backend/app/schemas/analytics.py — methodology: docs/ANALYTICS_METHODOLOGY.md
import type { MetricType } from "./ingestion";

export interface DailyValue {
  date: string; // YYYY-MM-DD, user's local day
  value: number;
  sample_count: number;
}

export interface BaselineStats {
  median: number;
  p25: number;
  p75: number;
  mean: number;
  robust_sd: number;
  min: number;
  max: number;
}

export interface Baseline {
  metric_type: MetricType;
  unit: string;
  status: "established" | "insufficient_data";
  confidence: "high" | "moderate" | null;
  days_with_data: number;
  min_days_required: number;
  window_days: number;
  coverage_pct: number;
  source_platform: string | null;
  stats: BaselineStats | null; // null when insufficient_data
  daily_values: DailyValue[];
}

export interface BaselinesResponse {
  methodology_version: string;
  as_of: string;
  timezone: string;
  window_start: string;
  window_end: string;
  baselines: Baseline[];
}

export interface Trend {
  metric_type: MetricType;
  unit: string;
  status: "ok" | "insufficient_data";
  insufficient_reason: "recent" | "reference" | "both" | null;
  direction: "above" | "below" | "in_line" | null;
  source_platform: string | null;
  recent_median: number | null;
  recent_days_with_data: number;
  min_recent_days: number;
  reference_days_with_data: number;
  min_reference_days: number;
  reference_stats: BaselineStats | null;
  change: number | null;
  change_pct: number | null;
  daily_values: DailyValue[];
}

export interface TrendsResponse {
  methodology_version: string;
  as_of: string;
  timezone: string;
  recent_start: string;
  recent_end: string;
  reference_start: string;
  reference_end: string;
  trends: Trend[];
}

export interface WorkoutTypeTotals {
  count: number;
  duration_minutes: number;
  distance_meters: number;
}

export interface WeekSummary {
  week_start: string;
  week_end: string;
  tracked_days: number;
  covered: boolean; // false → watch not worn enough; excluded, not counted as 0
  workout_count: number;
  total_duration_minutes: number;
  total_distance_meters: number;
  by_type: Record<string, WorkoutTypeTotals>;
  workout_ids: string[];
  duplicates_excluded: Record<string, string>; // same session recorded twice: excluded id -> kept id
}

export interface WorkoutMeasure {
  measure: "workouts_per_week" | "minutes_per_week";
  unit: string;
  baseline_status: "established" | "insufficient_data";
  confidence: "high" | "moderate" | null;
  baseline_covered_weeks: number;
  baseline_stats: BaselineStats | null;
  trend_status: "ok" | "insufficient_data";
  trend_insufficient_reason: "recent" | "reference" | "both" | null;
  recent_value: number | null;
  reference_covered_weeks: number;
  reference_stats: BaselineStats | null;
  direction: "above" | "below" | "in_line" | null;
  change: number | null;
  change_pct: number | null;
}

export interface WorkoutAnalyticsResponse {
  methodology_version: string;
  as_of: string;
  timezone: string;
  source_platform: string | null;
  min_tracked_days_per_week: number;
  min_covered_weeks: number;
  weeks: WeekSummary[]; // oldest → newest
  measures: WorkoutMeasure[];
}

export interface RunEntry {
  id: string;
  date: string;
  distance_meters: number | null;
  duration_seconds: number;
  pace_s_per_km: number | null;
  average_heart_rate_bpm: number | null;
  included: boolean;
  excluded_reason: "duplicate" | "no_distance" | "too_short" | "implausible_pace" | null;
  duplicate_of: string | null;
}

export interface RunningAnalyticsResponse {
  methodology_version: string;
  as_of: string;
  timezone: string;
  source_platform: string | null;
  list_start: string;
  baseline_start: string;
  recent_start: string;
  reference_start: string;
  reference_end: string;
  end: string;
  min_runs_for_baseline: number;
  min_recent_runs: number;
  min_reference_runs: number;
  baseline_status: "established" | "insufficient_data";
  confidence: "high" | "moderate" | null;
  baseline_runs: number;
  baseline_stats: BaselineStats | null; // pace in s/km — lower is faster
  baseline_median_distance_m: number | null;
  trend_status: "ok" | "insufficient_data";
  trend_insufficient_reason: "recent" | "reference" | "both" | null;
  recent_runs: number;
  recent_median_pace: number | null;
  reference_runs: number;
  reference_stats: BaselineStats | null;
  direction: "faster" | "slower" | "in_line" | null;
  change_s_per_km: number | null;
  change_pct: number | null;
  runs: RunEntry[]; // newest first
}
