"""Loads a user's measurements and runs the pure baseline computation."""

import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.analytics.baselines import (
    BASELINE_METRICS,
    BaselineResult,
    baseline_window,
    compute_baseline,
)
from app.analytics.daily_series import MeasurementRow, local_day
from app.analytics.running import RunningAnalytics, compute_running, run_windows
from app.analytics.trends import TREND_METRICS, TrendResult, compute_trend, trend_windows
from app.analytics.workouts import (
    WorkoutAnalytics,
    WorkoutRow,
    compute_workout_analytics,
    week_ranges,
)
from app.repositories import health_measurements as measurements_repo
from app.repositories import workouts as workouts_repo


def resolve_timezone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def today_in(tz: ZoneInfo) -> date:
    return datetime.now(tz).date()


def _load_rows(
    db: Session, user_id: uuid.UUID, tz: ZoneInfo, start: date, end: date
) -> list[MeasurementRow]:
    """This user's rows for analytics metrics covering local days [start, end].
    The query is padded by a day each side; exact local-day filtering happens
    in the pure layer, which knows the user's timezone."""
    query_start = datetime.combine(start - timedelta(days=1), time.min, tzinfo=tz)
    query_end = datetime.combine(end + timedelta(days=2), time.min, tzinfo=tz)
    return [
        MeasurementRow(
            metric_type=r.metric_type,
            value=r.value,
            source_platform=r.source_platform,
            measured_at=r.measured_at,
            ingested_at=r.ingested_at,
        )
        for r in measurements_repo.list_in_range(
            db, user_id, list(BASELINE_METRICS), query_start, query_end
        )
    ]


def compute_all_baselines(
    db: Session, user_id: uuid.UUID, tz: ZoneInfo, as_of: date
) -> list[BaselineResult]:
    start, end = baseline_window(as_of)
    rows = _load_rows(db, user_id, tz, start, end)
    return [compute_baseline(rows, metric, as_of, tz) for metric in BASELINE_METRICS]


def compute_all_trends(
    db: Session, user_id: uuid.UUID, tz: ZoneInfo, as_of: date
) -> list[TrendResult]:
    w = trend_windows(as_of)
    rows = _load_rows(db, user_id, tz, w.reference_start, w.recent_end)
    return [compute_trend(rows, metric, as_of, tz) for metric in TREND_METRICS]


def _load_workouts(db: Session, user_id: uuid.UUID, start: datetime, end: datetime) -> list[WorkoutRow]:
    return [
        WorkoutRow(
            id=str(w.id),
            source_platform=w.source_platform,
            workout_type=w.workout_type,
            start_at=w.start_at,
            duration_seconds=w.duration_seconds,
            distance_meters=w.distance_meters,
            average_heart_rate_bpm=w.average_heart_rate_bpm,
        )
        for w in workouts_repo.list_in_range(db, user_id, start, end)
    ]


def _padded(tz: ZoneInfo, start: date, end: date) -> tuple[datetime, datetime]:
    return (
        datetime.combine(start - timedelta(days=1), time.min, tzinfo=tz),
        datetime.combine(end + timedelta(days=2), time.min, tzinfo=tz),
    )


def compute_workouts(db: Session, user_id: uuid.UUID, tz: ZoneInfo, as_of: date) -> WorkoutAnalytics:
    ranges = week_ranges(as_of)
    query_start, query_end = _padded(tz, ranges[0][0], ranges[-1][1])
    workouts = _load_workouts(db, user_id, query_start, query_end)

    hr_days: dict[str, set[date]] = {}
    for source, measured_at in measurements_repo.list_timestamps(
        db, user_id, "heart_rate", query_start, query_end
    ):
        hr_days.setdefault(source, set()).add(local_day(measured_at, tz))

    return compute_workout_analytics(workouts, hr_days, as_of, tz)


def compute_running_analytics(db: Session, user_id: uuid.UUID, tz: ZoneInfo, as_of: date) -> RunningAnalytics:
    w = run_windows(as_of)
    query_start, query_end = _padded(tz, w.list_start, w.end)
    return compute_running(_load_workouts(db, user_id, query_start, query_end), as_of, tz)
