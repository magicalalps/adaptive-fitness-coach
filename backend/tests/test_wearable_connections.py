from tests.conftest import auth_headers, register_user


def test_connect_creates_connection(client):
    tokens = register_user(client, "runner@example.com")
    response = client.post(
        "/api/v1/wearable-connections",
        json={"platform": "apple_healthkit", "granted_scopes": ["steps", "heart_rate"]},
        headers=auth_headers(tokens),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["platform"] == "apple_healthkit"
    assert body["status"] == "connected"
    assert body["last_successful_sync_at"] is None


def test_connect_is_idempotent_per_platform(client):
    tokens = register_user(client, "runner@example.com")
    first = client.post(
        "/api/v1/wearable-connections",
        json={"platform": "apple_healthkit", "granted_scopes": ["steps"]},
        headers=auth_headers(tokens),
    ).json()

    second = client.post(
        "/api/v1/wearable-connections",
        json={"platform": "apple_healthkit", "granted_scopes": ["steps", "hrv"]},
        headers=auth_headers(tokens),
    ).json()

    assert second["id"] == first["id"]
    assert second["granted_scopes"] == ["steps", "hrv"]

    list_response = client.get("/api/v1/wearable-connections", headers=auth_headers(tokens))
    assert len(list_response.json()) == 1


def test_connections_are_scoped_to_user(client):
    tokens_a = register_user(client, "runner-a@example.com")
    tokens_b = register_user(client, "runner-b@example.com")

    client.post(
        "/api/v1/wearable-connections",
        json={"platform": "apple_healthkit"},
        headers=auth_headers(tokens_a),
    )

    list_response = client.get("/api/v1/wearable-connections", headers=auth_headers(tokens_b))
    assert list_response.json() == []


def test_disconnect_marks_status_without_deleting(client):
    tokens = register_user(client, "runner@example.com")
    connection = client.post(
        "/api/v1/wearable-connections",
        json={"platform": "apple_healthkit"},
        headers=auth_headers(tokens),
    ).json()

    response = client.delete(
        f"/api/v1/wearable-connections/{connection['id']}", headers=auth_headers(tokens)
    )
    assert response.status_code == 200
    assert response.json()["status"] == "disconnected"

    list_response = client.get("/api/v1/wearable-connections", headers=auth_headers(tokens))
    assert len(list_response.json()) == 1  # still present, just disconnected


def test_cannot_disconnect_another_users_connection(client):
    tokens_a = register_user(client, "runner-a@example.com")
    tokens_b = register_user(client, "runner-b@example.com")

    connection = client.post(
        "/api/v1/wearable-connections",
        json={"platform": "apple_healthkit"},
        headers=auth_headers(tokens_a),
    ).json()

    response = client.delete(
        f"/api/v1/wearable-connections/{connection['id']}", headers=auth_headers(tokens_b)
    )
    assert response.status_code == 404
