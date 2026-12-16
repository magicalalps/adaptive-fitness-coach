import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import settings
from app.security.passwords import hash_password, verify_password
from app.security.tokens import TokenError, decode_access_token, generate_refresh_token


def test_hash_password_roundtrip():
    password_hash = hash_password("correct-password-1")
    assert password_hash != "correct-password-1"
    assert verify_password("correct-password-1", password_hash)


def test_verify_password_rejects_wrong_password():
    password_hash = hash_password("correct-password-1")
    assert not verify_password("wrong-password", password_hash)


def test_access_token_roundtrip():
    user_id = uuid.uuid4()
    from app.security.tokens import create_access_token

    token = create_access_token(user_id)
    assert decode_access_token(token) == user_id


def test_access_token_rejects_expired_token():
    user_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    expired_payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": now - timedelta(minutes=30),
        "exp": now - timedelta(minutes=1),
    }
    expired_token = jwt.encode(expired_payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

    with pytest.raises(TokenError):
        decode_access_token(expired_token)


def test_access_token_rejects_wrong_token_type():
    now = datetime.now(timezone.utc)
    refresh_shaped_payload = {
        "sub": str(uuid.uuid4()),
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    token = jwt.encode(refresh_shaped_payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

    with pytest.raises(TokenError):
        decode_access_token(token)


def test_generate_refresh_token_is_not_stored_raw():
    raw_token, token_hash, expires_at = generate_refresh_token()
    assert raw_token != token_hash
    assert expires_at > datetime.now(timezone.utc)
