from tests.conftest import auth_headers, register_user


def test_create_and_list_goal(client):
    tokens = register_user(client, "runner@example.com")
    create_response = client.post(
        "/api/v1/goals",
        json={
            "goal_type": "improve_running_time",
            "description": "Break 25 minutes for 5K",
            "target_value": 25,
            "target_unit": "minutes",
        },
        headers=auth_headers(tokens),
    )
    assert create_response.status_code == 201
    assert create_response.json()["status"] == "active"

    list_response = client.get("/api/v1/goals", headers=auth_headers(tokens))
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1


def test_create_goal_rejects_unknown_goal_type(client):
    tokens = register_user(client, "runner@example.com")
    response = client.post(
        "/api/v1/goals",
        json={"goal_type": "become_invincible"},
        headers=auth_headers(tokens),
    )
    assert response.status_code == 422


def test_get_single_goal(client):
    tokens = register_user(client, "runner@example.com")
    created = client.post(
        "/api/v1/goals", json={"goal_type": "general_fitness"}, headers=auth_headers(tokens)
    ).json()

    response = client.get(f"/api/v1/goals/{created['id']}", headers=auth_headers(tokens))
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_update_goal_status(client):
    tokens = register_user(client, "runner@example.com")
    created = client.post(
        "/api/v1/goals", json={"goal_type": "general_fitness"}, headers=auth_headers(tokens)
    ).json()

    response = client.patch(
        f"/api/v1/goals/{created['id']}", json={"status": "completed"}, headers=auth_headers(tokens)
    )
    assert response.status_code == 200
    assert response.json()["status"] == "completed"


def test_delete_goal(client):
    tokens = register_user(client, "runner@example.com")
    created = client.post(
        "/api/v1/goals", json={"goal_type": "general_fitness"}, headers=auth_headers(tokens)
    ).json()

    delete_response = client.delete(f"/api/v1/goals/{created['id']}", headers=auth_headers(tokens))
    assert delete_response.status_code == 204

    list_response = client.get("/api/v1/goals", headers=auth_headers(tokens))
    assert list_response.json() == []


def test_user_cannot_access_another_users_goal(client):
    tokens_a = register_user(client, "runner-a@example.com")
    tokens_b = register_user(client, "runner-b@example.com")

    goal = client.post(
        "/api/v1/goals", json={"goal_type": "general_fitness"}, headers=auth_headers(tokens_a)
    ).json()

    response = client.get(f"/api/v1/goals/{goal['id']}", headers=auth_headers(tokens_b))
    assert response.status_code == 404

    list_response = client.get("/api/v1/goals", headers=auth_headers(tokens_b))
    assert list_response.json() == []


def test_user_cannot_delete_another_users_goal(client):
    tokens_a = register_user(client, "runner-a@example.com")
    tokens_b = register_user(client, "runner-b@example.com")

    goal = client.post(
        "/api/v1/goals", json={"goal_type": "general_fitness"}, headers=auth_headers(tokens_a)
    ).json()

    response = client.delete(f"/api/v1/goals/{goal['id']}", headers=auth_headers(tokens_b))
    assert response.status_code == 404

    still_there = client.get(f"/api/v1/goals/{goal['id']}", headers=auth_headers(tokens_a))
    assert still_there.status_code == 200
