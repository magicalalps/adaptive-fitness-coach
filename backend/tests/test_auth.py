from tests.conftest import auth_headers, register_user


def test_register_creates_user_and_returns_tokens(client):
    tokens = register_user(client, "runner@example.com")
    assert "access_token" in tokens
    assert "refresh_token" in tokens
    assert tokens["token_type"] == "bearer"


def test_register_duplicate_email_is_rejected(client):
    register_user(client, "runner@example.com")
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "runner@example.com", "password": "another-password-1"},
    )
    assert response.status_code == 409


def test_login_succeeds_with_correct_credentials(client):
    register_user(client, "runner@example.com", password="correct-password-1")
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "runner@example.com", "password": "correct-password-1"},
    )
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_login_fails_with_wrong_password(client):
    register_user(client, "runner@example.com", password="correct-password-1")
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "runner@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_login_fails_for_unknown_email(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "whatever-1"},
    )
    assert response.status_code == 401


def test_refresh_issues_new_pair_and_invalidates_old_refresh_token(client):
    tokens = register_user(client, "runner@example.com")

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    new_tokens = refreshed.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    reuse_attempt = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reuse_attempt.status_code == 401


def test_refresh_rejects_unknown_token(client):
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": "not-a-real-token"})
    assert response.status_code == 401


def test_logout_revokes_refresh_token(client):
    tokens = register_user(client, "runner@example.com")

    logout_response = client.post(
        "/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]}
    )
    assert logout_response.status_code == 204

    reuse_attempt = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reuse_attempt.status_code == 401


def test_protected_endpoint_rejects_missing_token(client):
    response = client.get("/api/v1/users/me")
    assert response.status_code == 401


def test_protected_endpoint_rejects_garbage_token(client):
    response = client.get("/api/v1/users/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401


def test_protected_endpoint_accepts_valid_token(client):
    tokens = register_user(client, "runner@example.com")
    response = client.get("/api/v1/users/me", headers=auth_headers(tokens))
    assert response.status_code == 200
    assert response.json()["email"] == "runner@example.com"
