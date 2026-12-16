import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.wearable_connection import WearableConnection
from app.repositories import wearable_connections as connections_repo
from app.schemas.wearable_connection import WearableConnectionCreate, WearableConnectionRead

router = APIRouter(prefix="/wearable-connections", tags=["wearable-connections"])


@router.get("", response_model=list[WearableConnectionRead])
def list_connections(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[WearableConnection]:
    return connections_repo.list_connections_for_user(db, current_user.id)


@router.post("", response_model=WearableConnectionRead, status_code=status.HTTP_201_CREATED)
def connect(
    payload: WearableConnectionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WearableConnection:
    return connections_repo.connect(
        db, current_user.id, payload.platform.value, payload.granted_scopes
    )


@router.delete("/{connection_id}", response_model=WearableConnectionRead)
def disconnect(
    connection_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WearableConnection:
    connection = connections_repo.get_connection_for_user(db, current_user.id, connection_id)
    if connection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="connection not found")
    return connections_repo.disconnect(db, connection)
