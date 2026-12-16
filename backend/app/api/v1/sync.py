from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.ingestion import service as ingestion_service
from app.models.user import User
from app.repositories import wearable_connections as connections_repo
from app.schemas.ingestion import (
    SyncMeasurementsRequest,
    SyncMeasurementsResponse,
    SyncWorkoutsRequest,
    SyncWorkoutsResponse,
)

router = APIRouter(prefix="/sync", tags=["sync"])


def _get_owned_active_connection(db: Session, user: User, connection_id):
    connection = connections_repo.get_connection_for_user(db, user.id, connection_id)
    if connection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="connection not found")
    return connection


@router.post("/measurements", response_model=SyncMeasurementsResponse)
def sync_measurements(
    payload: SyncMeasurementsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyncMeasurementsResponse:
    connection = _get_owned_active_connection(db, current_user, payload.connection_id)

    try:
        job, results = ingestion_service.ingest_measurements(
            db, current_user.id, connection, payload.sync_type, payload.measurements
        )
    except ingestion_service.ConnectionNotActiveError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="wearable connection is not active"
        ) from exc

    return SyncMeasurementsResponse(
        sync_job_id=job.id,
        accepted_count=job.records_ingested,
        duplicate_count=job.records_duplicate,
        rejected_count=job.records_rejected,
        results=results,
    )


@router.post("/workouts", response_model=SyncWorkoutsResponse)
def sync_workouts(
    payload: SyncWorkoutsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyncWorkoutsResponse:
    connection = _get_owned_active_connection(db, current_user, payload.connection_id)

    try:
        job, results = ingestion_service.ingest_workouts(
            db, current_user.id, connection, payload.sync_type, payload.workouts
        )
    except ingestion_service.ConnectionNotActiveError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="wearable connection is not active"
        ) from exc

    return SyncWorkoutsResponse(
        sync_job_id=job.id,
        accepted_count=job.records_ingested,
        duplicate_count=job.records_duplicate,
        rejected_count=job.records_rejected,
        results=results,
    )
