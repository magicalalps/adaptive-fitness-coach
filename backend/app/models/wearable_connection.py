import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class WearableConnection(Base):
    """A user's authorization to a wearable data source.

    `platform` and other enumerated values are validated at the Pydantic
    schema layer (see app/schemas/ingestion.py) rather than via a separate
    `data_sources` reference table — the MVP only supports two platforms,
    so a lookup table adds a join with no real benefit yet. See
    docs/DATABASE_DESIGN.md Milestone 2 addendum.
    """

    __tablename__ = "wearable_connections"
    __table_args__ = (UniqueConstraint("user_id", "platform", name="uq_wearable_connection_user_platform"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="connected", nullable=False)
    granted_scopes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    last_successful_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="wearable_connections")
    sync_jobs: Mapped[list["SyncJob"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )
