import uuid
from datetime import datetime

from sqlalchemy import func, tuple_
from sqlalchemy.orm import Session

from app.models.health_measurement import HealthMeasurement


def find_existing(
    db: Session, user_id: uuid.UUID, source_platform: str, keys: list[tuple[str, str]]
) -> dict[tuple[str, str], HealthMeasurement]:
    """keys is a list of (metric_type, original_source_id) pairs. Returns the
    existing rows for this user+platform, keyed the same way, so callers can
    decide whether to skip or update them (see AGGREGATE_METRIC_TYPES).
    """
    if not keys:
        return {}

    rows = (
        db.query(HealthMeasurement)
        .filter(
            HealthMeasurement.user_id == user_id,
            HealthMeasurement.source_platform == source_platform,
            tuple_(HealthMeasurement.metric_type, HealthMeasurement.original_source_id).in_(keys),
        )
        .all()
    )
    return {(row.metric_type, row.original_source_id): row for row in rows}


def bulk_insert(db: Session, measurements: list[HealthMeasurement]) -> None:
    if not measurements:
        return
    db.add_all(measurements)
    db.commit()


# --- Read side (all queries are scoped to user_id) -------------------------


def summarize_by_metric(db: Session, user_id: uuid.UUID, source_platform: str) -> list[dict]:
    """One entry per metric_type this user has from source_platform: record
    count, first/last measured_at, and the most recent stored row.
    """
    groups = (
        db.query(
            HealthMeasurement.metric_type,
            func.count(HealthMeasurement.id),
            func.min(HealthMeasurement.measured_at),
            func.max(HealthMeasurement.measured_at),
            func.max(HealthMeasurement.ingested_at),
        )
        .filter(
            HealthMeasurement.user_id == user_id,
            HealthMeasurement.source_platform == source_platform,
        )
        .group_by(HealthMeasurement.metric_type)
        .order_by(HealthMeasurement.metric_type)
        .all()
    )

    summaries = []
    for metric_type, count, first_at, last_at, last_ingested in groups:
        latest = (
            db.query(HealthMeasurement)
            .filter(
                HealthMeasurement.user_id == user_id,
                HealthMeasurement.source_platform == source_platform,
                HealthMeasurement.metric_type == metric_type,
            )
            .order_by(HealthMeasurement.measured_at.desc())
            .first()
        )
        summaries.append(
            {
                "metric_type": metric_type,
                "unit": latest.unit,
                "record_count": count,
                "first_measured_at": first_at,
                "last_measured_at": last_at,
                "latest_value": latest.value,
                "latest_source_device": latest.source_device,
                "last_ingested_at": last_ingested,
            }
        )
    return summaries


def list_recent(
    db: Session,
    user_id: uuid.UUID,
    source_platform: str,
    metric_type: str,
    limit: int,
    offset: int,
) -> list[HealthMeasurement]:
    return (
        db.query(HealthMeasurement)
        .filter(
            HealthMeasurement.user_id == user_id,
            HealthMeasurement.source_platform == source_platform,
            HealthMeasurement.metric_type == metric_type,
        )
        .order_by(HealthMeasurement.measured_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


def list_in_range(
    db: Session,
    user_id: uuid.UUID,
    metric_types: list[str],
    start: datetime,
    end: datetime,
) -> list[HealthMeasurement]:
    """All of this user's rows for the given metrics with start <= measured_at < end."""
    return (
        db.query(HealthMeasurement)
        .filter(
            HealthMeasurement.user_id == user_id,
            HealthMeasurement.metric_type.in_(metric_types),
            HealthMeasurement.measured_at >= start,
            HealthMeasurement.measured_at < end,
        )
        .all()
    )


def list_timestamps(
    db: Session, user_id: uuid.UUID, metric_type: str, start: datetime, end: datetime
) -> list[tuple[str, datetime]]:
    """(source_platform, measured_at) only — for coverage checks without loading values."""
    return (
        db.query(HealthMeasurement.source_platform, HealthMeasurement.measured_at)
        .filter(
            HealthMeasurement.user_id == user_id,
            HealthMeasurement.metric_type == metric_type,
            HealthMeasurement.measured_at >= start,
            HealthMeasurement.measured_at < end,
        )
        .all()
    )
