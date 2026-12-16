import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.models.user_profile import UserProfile
from app.schemas.auth import TokenPair
from app.security.passwords import hash_password, verify_password
from app.security.tokens import create_access_token, generate_refresh_token, hash_refresh_token


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


def register_user(db: Session, email: str, password: str, is_demo: bool = False) -> User:
    existing = db.query(User).filter(User.email == email).first()
    if existing is not None:
        raise EmailAlreadyRegisteredError(email)

    user = User(email=email, password_hash=hash_password(password), is_demo=is_demo)
    db.add(user)
    db.flush()

    profile = UserProfile(user_id=user.id)
    db.add(profile)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    user = db.query(User).filter(User.email == email).first()
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise InvalidCredentialsError()
    return user


def issue_token_pair(db: Session, user: User) -> TokenPair:
    access_token = create_access_token(user.id)
    raw_refresh_token, token_hash, expires_at = generate_refresh_token()

    db.add(RefreshToken(user_id=user.id, token_hash=token_hash, expires_at=expires_at))
    db.commit()

    return TokenPair(access_token=access_token, refresh_token=raw_refresh_token)


def refresh_token_pair(db: Session, raw_refresh_token: str) -> TokenPair:
    token_hash = hash_refresh_token(raw_refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()

    if stored is None or stored.revoked_at is not None:
        raise InvalidRefreshTokenError()

    expires_at = stored.expires_at
    if expires_at.tzinfo is None:
        # SQLite drops tzinfo on round-trip; our DateTime(timezone=True) columns
        # are always written in UTC, so a naive value read back is UTC.
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise InvalidRefreshTokenError()

    # Rotation: revoke the used token and issue a fresh pair.
    stored.revoked_at = datetime.now(timezone.utc)
    db.add(stored)
    db.commit()

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise InvalidRefreshTokenError()

    return issue_token_pair(db, user)


def revoke_refresh_token(db: Session, raw_refresh_token: str) -> None:
    token_hash = hash_refresh_token(raw_refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(timezone.utc)
        db.add(stored)
        db.commit()


def delete_account(db: Session, user_id: uuid.UUID) -> None:
    user = db.get(User, user_id)
    if user is not None:
        db.delete(user)
        db.commit()
