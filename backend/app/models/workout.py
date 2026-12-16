import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Workout(Base):
    """A discrete exercise session — distinct from the generic scalar
    health_measurements stream because workouts have session-level structure
    (see docs/DATABASE_DESIGN.md). HealthKit itself models workouts this way
    (HKWorkout vs. HKQuantitySample), so this mirrors the source data shape.

    `elevation_gain_meters` is accepted but will be null for most sources —
    true elevation gain requires workout route data, which Milestone 2's
    HealthKit integration does not read (see docs/DATA_DICTIONARY.md
    Milestone 2 addendum).
    """

    __tablename__ = "workouts"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "source_platform", "original_source_id", name="uq_workout_dedup_key"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sync_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sync_jobs.id", ondelete="SET NULL"), nullable=True
    )
    source_platform: Mapped[str] = mapped_column(String(32), nullable=False)
    original_source_id: Mapped[str] = mapped_column(String(255), nullable=False)
    workout_type: Mapped[str] = mapped_column(String(32), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    distance_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    average_heart_rate_bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    elevation_gain_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    heart_rate_zone_minutes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Python attr is `extra` because `metadata` is reserved on declarative
    # models (Base.metadata); the DB column itself is named `metadata`.
    extra: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="workouts")
