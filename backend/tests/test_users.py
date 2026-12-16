from tests.conftest import auth_headers, register_user


def test_get_profile_returns_defaults(client):
    tokens = register_user(client, "runner@example.com")
    response = client.get("/api/v1/users/me", headers=auth_headers(tokens))
    assert response.status_code == 200
    body = response.json()
    assert body["timezone"] == "UTC"
    assert body["units_preference"] == "metric"
    assert body["display_name"] is None


def test_update_profile_applies_partial_changes(client):
    tokens = register_user(client, "runner@example.com")
    response = client.patch(
        "/api/v1/users/me",
        json={"display_name": "Alex", "units_preference": "imperial"},
        headers=auth_headers(tokens),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["display_name"] == "Alex"
    assert body["units_preference"] == "imperial"
    assert body["timezone"] == "UTC"  # untouched field preserved


def test_delete_account_removes_access(client):
    tokens = register_user(client, "runner@example.com")
    delete_response = client.delete("/api/v1/users/me", headers=auth_headers(tokens))
    assert delete_response.status_code == 204

    login_attempt = client.post(
        "/api/v1/auth/login",
        json={"email": "runner@example.com", "password": "correct-password-1"},
    )
    assert login_attempt.status_code == 401


def test_delete_account_cascades_fitness_goals(client, db_session):
    from app.models.fitness_goal import FitnessGoal

    tokens = register_user(client, "runner@example.com")
    client.post(
        "/api/v1/goals",
        json={"goal_type": "general_fitness", "description": "Stay consistent"},
        headers=auth_headers(tokens),
    )

    client.delete("/api/v1/users/me", headers=auth_headers(tokens))

    assert db_session.query(FitnessGoal).count() == 0
