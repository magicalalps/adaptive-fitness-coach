from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserProfileRead, UserProfileUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserProfileRead)
def get_my_profile(current_user: User = Depends(get_current_user)) -> UserProfileRead:
    return UserProfileRead(
        user_id=current_user.id,
        email=current_user.email,
        display_name=current_user.profile.display_name,
        timezone=current_user.profile.timezone,
        units_preference=current_user.profile.units_preference,
        birth_year=current_user.profile.birth_year,
        sex_at_birth=current_user.profile.sex_at_birth,
    )


@router.patch("/me", response_model=UserProfileRead)
def update_my_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileRead:
    profile = current_user.profile
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(profile, field, value)
    db.add(profile)
    db.commit()
    db.refresh(profile)

    return UserProfileRead(
        user_id=current_user.id,
        email=current_user.email,
        display_name=profile.display_name,
        timezone=profile.timezone,
        units_preference=profile.units_preference,
        birth_year=profile.birth_year,
        sex_at_birth=profile.sex_at_birth,
    )


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    service.delete_account(db, current_user.id)
