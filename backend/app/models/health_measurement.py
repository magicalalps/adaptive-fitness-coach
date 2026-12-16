import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class HealthMeasurement(Base):
    """A single normalized scalar measurement — see docs/DATA_DICTIONARY.md.

    Dedup key: (user_id, metric_type, source_platform, original_source_id),
    enforced here as a unique constraint and checked at the application
    layer before insert (app/ingestion/service.py).
    """

    __tablename__ = "health_measurements"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "metric_type",
            "source_platform",
            "original_source_id",
            name="uq_health_measurement_dedup_key",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sync_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sync_jobs.id", ondelete="SET NULL"), nullable=True
    )
    metric_type: Mapped[str] = mapped_column(String(32), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    source_platform: Mapped[str] = mapped_column(String(32), nullable=False)
    source_device: Mapped[str | None] = mapped_column(String(100), nullable=True)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    original_source_id: Mapped[str] = mapped_column(String(255), nullable=False)
    measurement_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # Python attr is `extra` because `metadata` is reserved on declarative
    # models (Base.metadata); the DB column itself is named `metadata` to
    # match docs/DATA_DICTIONARY.md.
    extra: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)

    user: Mapped["User"] = relationship(back_populates="health_measurements")
