import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.workout import Workout


def find_existing_original_ids(
    db: Session, user_id: uuid.UUID, source_platform: str, original_source_ids: list[str]
) -> set[str]:
    if not original_source_ids:
        return set()

    rows = (
        db.query(Workout.original_source_id)
        .filter(
            Workout.user_id == user_id,
            Workout.source_platform == source_platform,
            Workout.original_source_id.in_(original_source_ids),
        )
        .all()
    )
    return {original_source_id for (original_source_id,) in rows}


def bulk_insert(db: Session, workouts: list[Workout]) -> None:
    if not workouts:
        return
    db.add_all(workouts)
    db.commit()


# --- Read side (all queries are scoped to user_id) -------------------------


def count_and_latest(db: Session, user_id: uuid.UUID, source_platform: str):
    return (
        db.query(func.count(Workout.id), func.max(Workout.start_at))
        .filter(Workout.user_id == user_id, Workout.source_platform == source_platform)
        .one()
    )


def list_recent(
    db: Session, user_id: uuid.UUID, source_platform: str, limit: int, offset: int
) -> list[Workout]:
    return (
        db.query(Workout)
        .filter(Workout.user_id == user_id, Workout.source_platform == source_platform)
        .order_by(Workout.start_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


def list_in_range(db: Session, user_id: uuid.UUID, start, end) -> list[Workout]:
    """This user's workouts with start <= start_at < end."""
    return (
        db.query(Workout)
        .filter(Workout.user_id == user_id, Workout.start_at >= start, Workout.start_at < end)
        .all()
    )
