import uuid

from sqlalchemy.orm import Session

from app.models.wearable_connection import WearableConnection


def list_connections_for_user(db: Session, user_id: uuid.UUID) -> list[WearableConnection]:
    return (
        db.query(WearableConnection)
        .filter(WearableConnection.user_id == user_id)
        .order_by(WearableConnection.created_at.desc())
        .all()
    )


def get_connection_for_user(
    db: Session, user_id: uuid.UUID, connection_id: uuid.UUID
) -> WearableConnection | None:
    return (
        db.query(WearableConnection)
        .filter(WearableConnection.id == connection_id, WearableConnection.user_id == user_id)
        .first()
    )


def connect(db: Session, user_id: uuid.UUID, platform: str, granted_scopes: list[str]) -> WearableConnection:
    """Create a connection, or reactivate/update an existing one for the same
    (user, platform) pair — connecting is idempotent from the client's
    perspective.
    """
    existing = (
        db.query(WearableConnection)
        .filter(WearableConnection.user_id == user_id, WearableConnection.platform == platform)
        .first()
    )
    if existing is not None:
        existing.status = "connected"
        existing.granted_scopes = granted_scopes
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return existing

    connection = WearableConnection(
        user_id=user_id, platform=platform, status="connected", granted_scopes=granted_scopes
    )
    db.add(connection)
    db.commit()
    db.refresh(connection)
    return connection


def disconnect(db: Session, connection: WearableConnection) -> WearableConnection:
    connection.status = "disconnected"
    db.add(connection)
    db.commit()
    db.refresh(connection)
    return connection
