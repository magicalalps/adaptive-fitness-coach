from tests.conftest import auth_headers, register_user


def _connect(client, tokens, platform="apple_healthkit"):
    return client.post(
        "/api/v1/wearable-connections", json={"platform": platform}, headers=auth_headers(tokens)
    ).json()["id"]


def _workout(original_source_id="hk-workout-1", workout_type="run"):
    return {
        "source_platform": "apple_healthkit",
        "original_source_id": original_source_id,
        "workout_type": workout_type,
        "start_at": "2026-11-10T07:00:00Z",
        "end_at": "2026-11-10T07:28:00Z",
        "duration_seconds": 1680,
        "distance_meters": 5000,
        "average_heart_rate_bpm": 152,
    }


def test_sync_accepts_valid_workout(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    response = client.post(
        "/api/v1/sync/workouts",
        json={"connection_id": connection_id, "sync_type": "backfill", "workouts": [_workout()]},
        headers=auth_headers(tokens),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["accepted_count"] == 1
    assert body["results"][0]["status"] == "accepted"


def test_sync_detects_duplicate_workout(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)
    payload = {"connection_id": connection_id, "sync_type": "incremental", "workouts": [_workout()]}

    client.post("/api/v1/sync/workouts", json=payload, headers=auth_headers(tokens))
    second = client.post("/api/v1/sync/workouts", json=payload, headers=auth_headers(tokens))

    assert second.json()["duplicate_count"] == 1


def test_sync_rejects_end_before_start(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    workout = _workout()
    workout["end_at"] = "2026-11-10T06:00:00Z"  # before start_at

    response = client.post(
        "/api/v1/sync/workouts",
        json={"connection_id": connection_id, "sync_type": "incremental", "workouts": [workout]},
        headers=auth_headers(tokens),
    )
    assert response.status_code == 422


def test_workouts_are_isolated_per_user(client):
    tokens_a = register_user(client, "runner-a@example.com")
    tokens_b = register_user(client, "runner-b@example.com")
    connection_a = _connect(client, tokens_a)

    client.post(
        "/api/v1/sync/workouts",
        json={"connection_id": connection_a, "sync_type": "backfill", "workouts": [_workout()]},
        headers=auth_headers(tokens_a),
    )

    connection_b = _connect(client, tokens_b)
    # Same original_source_id, different user — must not collide with user A's dedup key.
    response = client.post(
        "/api/v1/sync/workouts",
        json={"connection_id": connection_b, "sync_type": "backfill", "workouts": [_workout()]},
        headers=auth_headers(tokens_b),
    )
    assert response.json()["accepted_count"] == 1
