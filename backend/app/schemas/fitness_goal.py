import uuid
from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict


class GoalType(str, Enum):
    improve_running_time = "improve_running_time"
    increase_strength_consistency = "increase_strength_consistency"
    general_fitness = "general_fitness"
    hybrid_fitness = "hybrid_fitness"


class GoalStatus(str, Enum):
    active = "active"
    completed = "completed"
    abandoned = "abandoned"


class FitnessGoalCreate(BaseModel):
    goal_type: GoalType
    description: str | None = None
    target_value: float | None = None
    target_unit: str | None = None
    target_date: date | None = None


class FitnessGoalUpdate(BaseModel):
    description: str | None = None
    target_value: float | None = None
    target_unit: str | None = None
    target_date: date | None = None
    status: GoalStatus | None = None


class FitnessGoalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    goal_type: str
    description: str | None
    target_value: float | None
    target_unit: str | None
    target_date: date | None
    status: str
    created_at: datetime
    updated_at: datetime
