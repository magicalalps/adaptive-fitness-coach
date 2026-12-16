from datetime import date
from typing import Literal

from pydantic import BaseModel


class DailyValueRead(BaseModel):
    date: date
    value: float
    sample_count: int


class BaselineStatsRead(BaseModel):
    median: float
    p25: float
    p75: float
    mean: float
    robust_sd: float
    min: float
    max: float


class BaselineRead(BaseModel):
    metric_type: str
    unit: str
    status: Literal["established", "insufficient_data"]
    confidence: Literal["high", "moderate"] | None
    days_with_data: int
    min_days_required: int
    window_days: int
    coverage_pct: float
    source_platform: str | None
    # null whenever status == "insufficient_data" — never a low-confidence number
    stats: BaselineStatsRead | None
    # provenance: every daily value the baseline was computed from
    daily_values: list[DailyValueRead]


class BaselinesResponse(BaseModel):
    methodology_version: str
    as_of: date
    timezone: str
    window_start: date
    window_end: date
    baselines: list[BaselineRead]


class TrendRead(BaseModel):
    metric_type: str
    unit: str
    status: Literal["ok", "insufficient_data"]
    # which window lacked data: "recent" (last 7 days), "reference" (the 28 before), or "both"
    insufficient_reason: Literal["recent", "reference", "both"] | None
    direction: Literal["above", "below", "in_line"] | None
    source_platform: str | None
    recent_median: float | None
    recent_days_with_data: int
    min_recent_days: int
    reference_days_with_data: int
    min_reference_days: int
    # the "normal" the recent period is compared with; null when insufficient
    reference_stats: BaselineStatsRead | None
    change: float | None
    change_pct: float | None
    # provenance: every daily value in the reference + recent windows
    daily_values: list[DailyValueRead]


class TrendsResponse(BaseModel):
    methodology_version: str
    as_of: date
    timezone: str
    recent_start: date
    recent_end: date
    reference_start: date
    reference_end: date
    trends: list[TrendRead]


class WorkoutTypeTotalsRead(BaseModel):
    count: int
    duration_minutes: float
    distance_meters: float


class WeekSummaryRead(BaseModel):
    week_start: date
    week_end: date
    tracked_days: int
    # False → the wearable wasn't worn enough that week to tell "no workout"
    # from "not tracked"; the week is excluded from baselines and trends.
    covered: bool
    workout_count: int
    total_duration_minutes: float
    total_distance_meters: float
    by_type: dict[str, WorkoutTypeTotalsRead]
    workout_ids: list[str]
    # the same session recorded twice (e.g. by two apps): excluded id -> kept id
    duplicates_excluded: dict[str, str]


class WorkoutMeasureRead(BaseModel):
    measure: Literal["workouts_per_week", "minutes_per_week"]
    unit: str
    baseline_status: Literal["established", "insufficient_data"]
    confidence: Literal["high", "moderate"] | None
    baseline_covered_weeks: int
    baseline_stats: BaselineStatsRead | None
    trend_status: Literal["ok", "insufficient_data"]
    trend_insufficient_reason: Literal["recent", "reference", "both"] | None
    recent_value: float | None
    reference_covered_weeks: int
    reference_stats: BaselineStatsRead | None
    direction: Literal["above", "below", "in_line"] | None
    change: float | None
    change_pct: float | None


class WorkoutAnalyticsResponse(BaseModel):
    methodology_version: str
    as_of: date
    timezone: str
    source_platform: str | None
    min_tracked_days_per_week: int
    min_covered_weeks: int
    weeks: list[WeekSummaryRead]  # oldest → newest; the last is "last week"
    measures: list[WorkoutMeasureRead]


class RunRead(BaseModel):
    id: str
    date: date
    distance_meters: float | None
    duration_seconds: float
    pace_s_per_km: float | None
    average_heart_rate_bpm: float | None
    included: bool
    excluded_reason: Literal["duplicate", "no_distance", "too_short", "implausible_pace"] | None
    duplicate_of: str | None


class RunningAnalyticsResponse(BaseModel):
    methodology_version: str
    as_of: date
    timezone: str
    source_platform: str | None
    list_start: date
    baseline_start: date
    recent_start: date
    reference_start: date
    reference_end: date
    end: date
    min_runs_for_baseline: int
    min_recent_runs: int
    min_reference_runs: int
    # pace is seconds per km: lower = faster
    baseline_status: Literal["established", "insufficient_data"]
    confidence: Literal["high", "moderate"] | None
    baseline_runs: int
    baseline_stats: BaselineStatsRead | None
    baseline_median_distance_m: float | None
    trend_status: Literal["ok", "insufficient_data"]
    trend_insufficient_reason: Literal["recent", "reference", "both"] | None
    recent_runs: int
    recent_median_pace: float | None
    reference_runs: int
    reference_stats: BaselineStatsRead | None
    direction: Literal["faster", "slower", "in_line"] | None
    change_s_per_km: float | None
    change_pct: float | None
    runs: list[RunRead]  # newest first, including excluded runs (with reason)
