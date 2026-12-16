"""Read-side schemas for synced health data.

These return stored values exactly as ingested — no aggregation, baselines,
or derived numbers (those arrive with Milestone 3 analytics).
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MetricSummary(BaseModel):
    metric_type: str
    unit: str
    record_count: int
    first_measured_at: datetime
    last_measured_at: datetime
    latest_value: float
    latest_source_device: str | None
    last_ingested_at: datetime | None


class HealthDataSummary(BaseModel):
    source_platform: str
    metrics: list[MetricSummary]
    workout_count: int
    last_workout_at: datetime | None


class MeasurementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    metric_type: str
    value: float
    unit: str
    source_platform: str
    source_device: str | None
    measured_at: datetime
    measurement_type: str


class WorkoutRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_platform: str
    workout_type: str
    start_at: datetime
    end_at: datetime
    duration_seconds: float
    distance_meters: float | None
    average_heart_rate_bpm: float | None
