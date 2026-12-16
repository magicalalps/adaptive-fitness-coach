from tests.conftest import auth_headers, register_user


def _connect(client, tokens, platform="apple_healthkit"):
    return client.post(
        "/api/v1/wearable-connections", json={"platform": platform}, headers=auth_headers(tokens)
    ).json()["id"]


def _measurement(
    metric_type="steps",
    value=8200,
    unit="count",
    original_source_id="hk-steps-1",
    measured_at="2026-11-10T07:00:00Z",
    measurement_type="measured",
):
    return {
        "metric_type": metric_type,
        "value": value,
        "unit": unit,
        "source_platform": "apple_healthkit",
        "source_device": "Apple Watch Series 9",
        "measured_at": measured_at,
        "original_source_id": original_source_id,
        "measurement_type": measurement_type,
    }


def test_sync_accepts_valid_batch(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    response = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": connection_id,
            "sync_type": "backfill",
            "measurements": [_measurement(), _measurement(metric_type="hrv", value=55, unit="ms", original_source_id="hk-hrv-1", measurement_type="estimated")],
        },
        headers=auth_headers(tokens),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["accepted_count"] == 2
    assert body["duplicate_count"] == 0
    assert body["rejected_count"] == 0

    connections = client.get("/api/v1/wearable-connections", headers=auth_headers(tokens)).json()
    assert connections[0]["last_successful_sync_at"] is not None


def test_sync_detects_duplicates_across_requests(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    payload = {
        "connection_id": connection_id,
        "sync_type": "incremental",
        "measurements": [_measurement()],
    }
    client.post("/api/v1/sync/measurements", json=payload, headers=auth_headers(tokens))

    second = client.post("/api/v1/sync/measurements", json=payload, headers=auth_headers(tokens))
    body = second.json()
    assert body["accepted_count"] == 0
    assert body["duplicate_count"] == 1
    assert body["results"][0]["status"] == "duplicate"


def test_sync_detects_duplicates_within_same_batch(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    response = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": connection_id,
            "sync_type": "backfill",
            "measurements": [_measurement(), _measurement()],
        },
        headers=auth_headers(tokens),
    )
    body = response.json()
    assert body["accepted_count"] == 1
    assert body["duplicate_count"] == 1


def test_sync_rejects_out_of_range_value(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    response = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": connection_id,
            "sync_type": "incremental",
            "measurements": [_measurement(metric_type="resting_heart_rate", value=400, unit="bpm")],
        },
        headers=auth_headers(tokens),
    )
    body = response.json()
    assert body["accepted_count"] == 0
    assert body["rejected_count"] == 1
    assert "outside plausible range" in body["results"][0]["reason"]


def test_sync_rejects_unknown_metric_type(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    response = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": connection_id,
            "sync_type": "incremental",
            "measurements": [_measurement(metric_type="made_up_metric")],
        },
        headers=auth_headers(tokens),
    )
    assert response.status_code == 422


def test_sync_rejects_naive_timestamp(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    response = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": connection_id,
            "sync_type": "incremental",
            "measurements": [_measurement(measured_at="2026-11-10T07:00:00")],
        },
        headers=auth_headers(tokens),
    )
    assert response.status_code == 422


def test_sync_rejects_request_for_another_users_connection(client):
    tokens_a = register_user(client, "runner-a@example.com")
    tokens_b = register_user(client, "runner-b@example.com")
    connection_id = _connect(client, tokens_a)

    response = client.post(
        "/api/v1/sync/measurements",
        json={"connection_id": connection_id, "sync_type": "incremental", "measurements": [_measurement()]},
        headers=auth_headers(tokens_b),
    )
    assert response.status_code == 404


def test_sync_rejects_disconnected_connection(client):
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)
    client.delete(f"/api/v1/wearable-connections/{connection_id}", headers=auth_headers(tokens))

    response = client.post(
        "/api/v1/sync/measurements",
        json={"connection_id": connection_id, "sync_type": "incremental", "measurements": [_measurement()]},
        headers=auth_headers(tokens),
    )
    assert response.status_code == 409


def test_resync_of_aggregate_metric_updates_stored_value(client, db_session):
    """Daily-aggregate metrics (steps, distance, active_minutes, sleep_duration)
    get recomputed by the source as more of the day's data arrives — a resync
    with the same original_source_id but a new value should update the row,
    not be skipped as a duplicate (see AGGREGATE_METRIC_TYPES).
    """
    from app.models.health_measurement import HealthMeasurement

    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    first = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": connection_id,
            "sync_type": "incremental",
            "measurements": [_measurement(value=4000)],
        },
        headers=auth_headers(tokens),
    ).json()
    assert first["results"][0]["status"] == "accepted"

    second = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": connection_id,
            "sync_type": "incremental",
            "measurements": [_measurement(value=8200)],
        },
        headers=auth_headers(tokens),
    ).json()
    assert second["results"][0]["status"] == "updated"
    assert second["accepted_count"] == 1
    assert second["duplicate_count"] == 0

    stored = db_session.query(HealthMeasurement).filter_by(original_source_id="hk-steps-1").one()
    assert stored.value == 8200


def test_resync_of_point_sample_metric_is_still_a_duplicate(client):
    """Unlike aggregate metrics, a single heart-rate/HRV reading is immutable
    once recorded — a resync under the same id must always be a no-op, even
    if (implausibly) the value differs.
    """
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    payload_base = {"connection_id": connection_id, "sync_type": "incremental"}
    client.post(
        "/api/v1/sync/measurements",
        json={**payload_base, "measurements": [_measurement(metric_type="hrv", value=55, unit="ms", original_source_id="hk-hrv-1", measurement_type="estimated")]},
        headers=auth_headers(tokens),
    )

    second = client.post(
        "/api/v1/sync/measurements",
        json={**payload_base, "measurements": [_measurement(metric_type="hrv", value=60, unit="ms", original_source_id="hk-hrv-1", measurement_type="estimated")]},
        headers=auth_headers(tokens),
    ).json()
    assert second["results"][0]["status"] == "duplicate"
    assert second["duplicate_count"] == 1


def test_late_arriving_backfill_measurement_is_accepted(client):
    """A backfill sync for an old date range should be accepted normally —
    only the dedup key (metric_type, original_source_id) matters, not recency.
    """
    tokens = register_user(client, "runner@example.com")
    connection_id = _connect(client, tokens)

    response = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": connection_id,
            "sync_type": "backfill",
            "measurements": [_measurement(measured_at="2024-01-01T07:00:00Z", original_source_id="hk-steps-old")],
        },
        headers=auth_headers(tokens),
    )
    assert response.json()["accepted_count"] == 1
