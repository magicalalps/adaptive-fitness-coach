import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.models.fitness_goal import FitnessGoal
from app.models.user import User
from app.repositories import goals as goals_repo
from app.schemas.fitness_goal import FitnessGoalCreate, FitnessGoalRead, FitnessGoalUpdate

router = APIRouter(prefix="/goals", tags=["goals"])


@router.get("", response_model=list[FitnessGoalRead])
def list_goals(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[FitnessGoal]:
    return goals_repo.list_goals_for_user(db, current_user.id)


@router.post("", response_model=FitnessGoalRead, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: FitnessGoalCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FitnessGoal:
    goal = FitnessGoal(user_id=current_user.id, **payload.model_dump())
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


def _get_owned_goal_or_404(db: Session, user: User, goal_id: uuid.UUID) -> FitnessGoal:
    goal = goals_repo.get_goal_for_user(db, user.id, goal_id)
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="goal not found")
    return goal


@router.get("/{goal_id}", response_model=FitnessGoalRead)
def get_goal(
    goal_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FitnessGoal:
    return _get_owned_goal_or_404(db, current_user, goal_id)


@router.patch("/{goal_id}", response_model=FitnessGoalRead)
def update_goal(
    goal_id: uuid.UUID,
    payload: FitnessGoalUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FitnessGoal:
    goal = _get_owned_goal_or_404(db, current_user, goal_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(goal, field, value)
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(
    goal_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    goal = _get_owned_goal_or_404(db, current_user, goal_id)
    db.delete(goal)
    db.commit()
