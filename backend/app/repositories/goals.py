import uuid

from sqlalchemy.orm import Session

from app.models.fitness_goal import FitnessGoal


def list_goals_for_user(db: Session, user_id: uuid.UUID) -> list[FitnessGoal]:
    return (
        db.query(FitnessGoal)
        .filter(FitnessGoal.user_id == user_id)
        .order_by(FitnessGoal.created_at.desc())
        .all()
    )


def get_goal_for_user(db: Session, user_id: uuid.UUID, goal_id: uuid.UUID) -> FitnessGoal | None:
    return (
        db.query(FitnessGoal)
        .filter(FitnessGoal.id == goal_id, FitnessGoal.user_id == user_id)
        .first()
    )
