import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.health_measurement import HealthMeasurement
from app.models.sync_job import SyncJob
from app.models.wearable_connection import WearableConnection
from app.models.workout import Workout
from app.repositories import health_measurements as measurements_repo
from app.repositories import workouts as workouts_repo
from app.schemas.ingestion import (
    AGGREGATE_METRIC_TYPES,
    METRIC_SANITY_BOUNDS,
    MeasurementIn,
    MeasurementResult,
    WorkoutIn,
    WorkoutResult,
)


class ConnectionNotActiveError(Exception):
    pass


def _start_sync_job(db: Session, connection: WearableConnection, sync_type: str, data_kind: str, received: int) -> SyncJob:
    if connection.status != "connected":
        raise ConnectionNotActiveError(connection.id)

    job = SyncJob(
        wearable_connection_id=connection.id,
        sync_type=sync_type,
        data_kind=data_kind,
        status="running",
        records_received=received,
    )
    db.add(job)
    db.flush()
    return job


def _finish_sync_job(db: Session, job: SyncJob, accepted: int, duplicate: int, rejected: int) -> None:
    job.status = "succeeded"
    job.completed_at = datetime.now(timezone.utc)
    job.records_ingested = accepted
    job.records_duplicate = duplicate
    job.records_rejected = rejected
    db.add(job)
    db.commit()


def ingest_measurements(
    db: Session,
    user_id: uuid.UUID,
    connection: WearableConnection,
    sync_type: str,
    items: list[MeasurementIn],
) -> tuple[SyncJob, list[MeasurementResult]]:
    job = _start_sync_job(db, connection, sync_type, "measurements", len(items))

    existing = measurements_repo.find_existing(
        db, user_id, connection.platform, [(item.metric_type.value, item.original_source_id) for item in items]
    )

    results: list[MeasurementResult] = []
    to_insert: list[HealthMeasurement] = []
    seen_in_batch: set[tuple[str, str]] = set()
    accepted = duplicate = rejected = 0

    for item in items:
        key = (item.metric_type.value, item.original_source_id)

        if key in seen_in_batch:
            results.append(
                MeasurementResult(
                    original_source_id=item.original_source_id,
                    metric_type=item.metric_type,
                    status="duplicate",
                )
            )
            duplicate += 1
            continue

        existing_row = existing.get(key)
        if existing_row is not None:
            seen_in_batch.add(key)
            if item.metric_type in AGGREGATE_METRIC_TYPES and existing_row.value != item.value:
                existing_row.value = item.value
                existing_row.ingested_at = datetime.now(timezone.utc)
                db.add(existing_row)
                results.append(
                    MeasurementResult(
                        original_source_id=item.original_source_id,
                        metric_type=item.metric_type,
                        status="updated",
                    )
                )
                accepted += 1
            else:
                results.append(
                    MeasurementResult(
                        original_source_id=item.original_source_id,
                        metric_type=item.metric_type,
                        status="duplicate",
                    )
                )
                duplicate += 1
            continue

        bounds = METRIC_SANITY_BOUNDS.get(item.metric_type)
        if bounds is not None and not (bounds[0] <= item.value <= bounds[1]):
            results.append(
                MeasurementResult(
                    original_source_id=item.original_source_id,
                    metric_type=item.metric_type,
                    status="rejected",
                    reason=f"value {item.value} outside plausible range {bounds}",
                )
            )
            rejected += 1
            continue

        seen_in_batch.add(key)
        to_insert.append(
            HealthMeasurement(
                user_id=user_id,
                sync_job_id=job.id,
                metric_type=item.metric_type.value,
                value=item.value,
                unit=item.unit,
                source_platform=item.source_platform.value,
                source_device=item.source_device,
                measured_at=item.measured_at,
                original_source_id=item.original_source_id,
                measurement_type=item.measurement_type.value,
                extra=item.metadata,
            )
        )
        results.append(
            MeasurementResult(
                original_source_id=item.original_source_id,
                metric_type=item.metric_type,
                status="accepted",
            )
        )
        accepted += 1

    measurements_repo.bulk_insert(db, to_insert)
    connection.last_successful_sync_at = datetime.now(timezone.utc)
    db.add(connection)
    _finish_sync_job(db, job, accepted, duplicate, rejected)

    return job, results


def ingest_workouts(
    db: Session,
    user_id: uuid.UUID,
    connection: WearableConnection,
    sync_type: str,
    items: list[WorkoutIn],
) -> tuple[SyncJob, list[WorkoutResult]]:
    job = _start_sync_job(db, connection, sync_type, "workouts", len(items))

    existing_ids = workouts_repo.find_existing_original_ids(
        db, user_id, connection.platform, [item.original_source_id for item in items]
    )

    results: list[WorkoutResult] = []
    to_insert: list[Workout] = []
    seen_in_batch: set[str] = set()
    accepted = duplicate = rejected = 0

    for item in items:
        if item.original_source_id in existing_ids or item.original_source_id in seen_in_batch:
            results.append(WorkoutResult(original_source_id=item.original_source_id, status="duplicate"))
            duplicate += 1
            continue

        seen_in_batch.add(item.original_source_id)
        to_insert.append(
            Workout(
                user_id=user_id,
                sync_job_id=job.id,
                source_platform=item.source_platform.value,
                original_source_id=item.original_source_id,
                workout_type=item.workout_type,
                start_at=item.start_at,
                end_at=item.end_at,
                duration_seconds=item.duration_seconds,
                distance_meters=item.distance_meters,
                average_heart_rate_bpm=item.average_heart_rate_bpm,
                elevation_gain_meters=item.elevation_gain_meters,
                heart_rate_zone_minutes=item.heart_rate_zone_minutes,
                extra=item.metadata,
            )
        )
        results.append(WorkoutResult(original_source_id=item.original_source_id, status="accepted"))
        accepted += 1

    workouts_repo.bulk_insert(db, to_insert)
    connection.last_successful_sync_at = datetime.now(timezone.utc)
    db.add(connection)
    _finish_sync_job(db, job, accepted, duplicate, rejected)

    return job, results
