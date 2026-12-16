import uuid
from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SourcePlatform(str, Enum):
    apple_healthkit = "apple_healthkit"
    android_health_connect = "android_health_connect"


class MeasurementType(str, Enum):
    measured = "measured"
    estimated = "estimated"
    derived = "derived"


class MetricType(str, Enum):
    """Scalar metric types ingestible via /sync/measurements. Running-specific
    attributes (pace, speed, elevation_gain, heart-rate zones) live on
    Workout rows instead — see docs/DATA_DICTIONARY.md Milestone 2 addendum.
    """

    steps = "steps"
    distance = "distance"
    active_minutes = "active_minutes"
    resting_heart_rate = "resting_heart_rate"
    heart_rate = "heart_rate"
    hrv = "hrv"
    vo2_max = "vo2_max"
    sleep_duration = "sleep_duration"


# Daily-aggregate metrics are recomputed by the source platform as a day's
# data arrives (e.g. a step count recalculated after a late-syncing sample).
# Re-syncing the same (metric_type, original_source_id) key for these should
# update the stored value rather than being skipped as a duplicate — unlike
# point-sample metrics (a single heart rate/HRV reading), which are
# immutable once recorded and should always be skipped on resync. See
# docs/DATA_DICTIONARY.md Milestone 2 addendum.
AGGREGATE_METRIC_TYPES: frozenset[MetricType] = frozenset(
    {MetricType.steps, MetricType.distance, MetricType.active_minutes, MetricType.sleep_duration}
)


# Sanity bounds used to reject physically implausible values without hard-failing
# the whole sync request — see docs/DATA_DICTIONARY.md Milestone 2 addendum.
METRIC_SANITY_BOUNDS: dict[MetricType, tuple[float, float]] = {
    MetricType.steps: (0, 200_000),
    MetricType.distance: (0, 500_000),  # meters/day
    MetricType.active_minutes: (0, 1440),
    MetricType.resting_heart_rate: (20, 250),
    MetricType.heart_rate: (20, 250),
    MetricType.hrv: (0, 500),
    MetricType.vo2_max: (10, 90),
    MetricType.sleep_duration: (0, 1440),
}


def _require_timezone_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return value


class MeasurementIn(BaseModel):
    metric_type: MetricType
    value: float
    unit: str
    source_platform: SourcePlatform
    source_device: str | None = None
    measured_at: datetime
    original_source_id: str = Field(min_length=1, max_length=255)
    measurement_type: MeasurementType
    metadata: dict | None = None

    _validate_measured_at = field_validator("measured_at")(_require_timezone_aware)


class MeasurementResult(BaseModel):
    original_source_id: str
    metric_type: MetricType
    status: Literal["accepted", "updated", "duplicate", "rejected"]
    reason: str | None = None


class SyncMeasurementsRequest(BaseModel):
    connection_id: uuid.UUID
    sync_type: Literal["incremental", "backfill"]
    measurements: list[MeasurementIn] = Field(max_length=1000)


class SyncMeasurementsResponse(BaseModel):
    sync_job_id: uuid.UUID
    accepted_count: int
    duplicate_count: int
    rejected_count: int
    results: list[MeasurementResult]


WorkoutType = Literal["run", "walk", "cycle", "strength", "other"]


class WorkoutIn(BaseModel):
    source_platform: SourcePlatform
    original_source_id: str = Field(min_length=1, max_length=255)
    workout_type: WorkoutType
    start_at: datetime
    end_at: datetime
    duration_seconds: float = Field(gt=0)
    distance_meters: float | None = Field(default=None, ge=0)
    average_heart_rate_bpm: float | None = Field(default=None, ge=20, le=250)
    elevation_gain_meters: float | None = Field(default=None, ge=0)
    heart_rate_zone_minutes: dict[str, float] | None = None
    metadata: dict | None = None

    _validate_start_at = field_validator("start_at")(_require_timezone_aware)
    _validate_end_at = field_validator("end_at")(_require_timezone_aware)

    @field_validator("end_at")
    @classmethod
    def end_after_start(cls, end_at: datetime, info) -> datetime:
        start_at = info.data.get("start_at")
        if start_at is not None and end_at < start_at:
            raise ValueError("end_at must not be before start_at")
        return end_at


class WorkoutResult(BaseModel):
    original_source_id: str
    status: Literal["accepted", "duplicate", "rejected"]
    reason: str | None = None


class SyncWorkoutsRequest(BaseModel):
    connection_id: uuid.UUID
    sync_type: Literal["incremental", "backfill"]
    workouts: list[WorkoutIn] = Field(max_length=500)


class SyncWorkoutsResponse(BaseModel):
    sync_job_id: uuid.UUID
    accepted_count: int
    duplicate_count: int
    rejected_count: int
    results: list[WorkoutResult]
