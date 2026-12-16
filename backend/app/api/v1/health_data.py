"""Read-only view of the authenticated user's synced health data, per source.

Returns stored values as ingested — no analytics. Every query is filtered by
current_user.id, so one user can never read another user's rows.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.repositories import health_measurements as measurements_repo
from app.repositories import workouts as workouts_repo
from app.schemas.health_data import (
    HealthDataSummary,
    MeasurementRead,
    MetricSummary,
    WorkoutRead,
)
from app.schemas.ingestion import MetricType, SourcePlatform

router = APIRouter(prefix="/health-data", tags=["health-data"])


@router.get("/summary", response_model=HealthDataSummary)
def get_summary(
    source_platform: SourcePlatform = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HealthDataSummary:
    metrics = measurements_repo.summarize_by_metric(db, current_user.id, source_platform.value)
    workout_count, last_workout_at = workouts_repo.count_and_latest(
        db, current_user.id, source_platform.value
    )
    return HealthDataSummary(
        source_platform=source_platform.value,
        metrics=[MetricSummary(**m) for m in metrics],
        workout_count=workout_count,
        last_workout_at=last_workout_at,
    )


@router.get("/measurements", response_model=list[MeasurementRead])
def list_measurements(
    source_platform: SourcePlatform = Query(...),
    metric_type: MetricType = Query(...),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return measurements_repo.list_recent(
        db, current_user.id, source_platform.value, metric_type.value, limit, offset
    )


@router.get("/workouts", response_model=list[WorkoutRead])
def list_workouts(
    source_platform: SourcePlatform = Query(...),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return workouts_repo.list_recent(db, current_user.id, source_platform.value, limit, offset)
