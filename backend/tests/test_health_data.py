"""Read-side /health-data endpoints: user scoping, source filtering, ordering.

Synthetic data only.
"""

from tests.conftest import auth_headers, register_user


def _connect(client, tokens, platform="apple_healthkit"):
    return client.post(
        "/api/v1/wearable-connections", json={"platform": platform}, headers=auth_headers(tokens)
    ).json()["id"]


def _m(metric_type, value, unit, sid, measured_at, platform="apple_healthkit"):
    return {
        "metric_type": metric_type,
        "value": value,
        "unit": unit,
        "source_platform": platform,
        "source_device": "Synthetic Watch",
        "measured_at": measured_at,
        "original_source_id": sid,
        "measurement_type": "measured",
    }


def _sync(client, tokens, connection_id, measurements):
    r = client.post(
        "/api/v1/sync/measurements",
        json={"connection_id": connection_id, "sync_type": "backfill", "measurements": measurements},
        headers=auth_headers(tokens),
    )
    assert r.status_code == 200, r.text
    assert r.json()["rejected_count"] == 0


def _sync_workout(client, tokens, connection_id, sid, start, end):
    r = client.post(
        "/api/v1/sync/workouts",
        json={
            "connection_id": connection_id,
            "sync_type": "backfill",
            "workouts": [
                {
                    "source_platform": "apple_healthkit",
                    "original_source_id": sid,
                    "workout_type": "run",
                    "start_at": start,
                    "end_at": end,
                    "duration_seconds": 1800,
                    "distance_meters": 5000,
                    "average_heart_rate_bpm": 150,
                }
            ],
        },
        headers=auth_headers(tokens),
    )
    assert r.status_code == 200, r.text


def _seed_user(client, email):
    tokens = register_user(client, email)
    cid = _connect(client, tokens)
    _sync(
        client,
        tokens,
        cid,
        [
            _m("steps", 8000, "count", "steps:2026-11-10", "2026-11-09T18:30:00Z"),
            _m("steps", 9500, "count", "steps:2026-11-11", "2026-11-10T18:30:00Z"),
            _m("heart_rate", 62, "bpm", "hr-1", "2026-11-10T07:00:00Z"),
            _m("heart_rate", 71, "bpm", "hr-2", "2026-11-10T09:00:00Z"),
            _m("heart_rate", 58, "bpm", "hr-3", "2026-11-10T08:00:00Z"),
        ],
    )
    _sync_workout(client, tokens, cid, "w-1", "2026-11-08T06:00:00Z", "2026-11-08T06:30:00Z")
    _sync_workout(client, tokens, cid, "w-2", "2026-11-10T06:00:00Z", "2026-11-10T06:30:00Z")
    return tokens


SRC = {"source_platform": "apple_healthkit"}


def test_requires_auth(client):
    assert client.get("/api/v1/health-data/summary", params=SRC).status_code == 401
    assert (
        client.get(
            "/api/v1/health-data/measurements", params={**SRC, "metric_type": "steps"}
        ).status_code
        == 401
    )
    assert client.get("/api/v1/health-data/workouts", params=SRC).status_code == 401


def test_summary_per_metric(client):
    tokens = _seed_user(client, "a@example.com")
    body = client.get(
        "/api/v1/health-data/summary", params=SRC, headers=auth_headers(tokens)
    ).json()

    assert body["source_platform"] == "apple_healthkit"
    by_metric = {m["metric_type"]: m for m in body["metrics"]}
    assert set(by_metric) == {"steps", "heart_rate"}

    hr = by_metric["heart_rate"]
    assert hr["record_count"] == 3
    assert hr["unit"] == "bpm"
    # latest_value is the most recent by measured_at, not insertion order
    assert hr["latest_value"] == 71
    assert hr["first_measured_at"].startswith("2026-11-10T07:00:00")
    assert hr["last_measured_at"].startswith("2026-11-10T09:00:00")

    assert by_metric["steps"]["record_count"] == 2
    assert by_metric["steps"]["latest_value"] == 9500

    assert body["workout_count"] == 2
    assert body["last_workout_at"].startswith("2026-11-10T06:00:00")


def test_summary_empty_for_new_user(client):
    tokens = register_user(client, "new@example.com")
    body = client.get(
        "/api/v1/health-data/summary", params=SRC, headers=auth_headers(tokens)
    ).json()
    assert body["metrics"] == []
    assert body["workout_count"] == 0
    assert body["last_workout_at"] is None


def test_measurements_newest_first_with_limit_and_offset(client):
    tokens = _seed_user(client, "a@example.com")
    url = "/api/v1/health-data/measurements"
    params = {**SRC, "metric_type": "heart_rate"}

    rows = client.get(url, params=params, headers=auth_headers(tokens)).json()
    assert [r["value"] for r in rows] == [71, 58, 62]

    page = client.get(
        url, params={**params, "limit": 1, "offset": 1}, headers=auth_headers(tokens)
    ).json()
    assert [r["value"] for r in page] == [58]


def test_workouts_newest_first(client):
    tokens = _seed_user(client, "a@example.com")
    rows = client.get(
        "/api/v1/health-data/workouts", params=SRC, headers=auth_headers(tokens)
    ).json()
    assert [r["start_at"][:10] for r in rows] == ["2026-11-10", "2026-11-08"]
    assert rows[0]["distance_meters"] == 5000


def test_cannot_see_other_users_data(client):
    _seed_user(client, "owner@example.com")
    other = register_user(client, "other@example.com")
    h = auth_headers(other)

    summary = client.get("/api/v1/health-data/summary", params=SRC, headers=h).json()
    assert summary["metrics"] == [] and summary["workout_count"] == 0
    assert (
        client.get(
            "/api/v1/health-data/measurements",
            params={**SRC, "metric_type": "heart_rate"},
            headers=h,
        ).json()
        == []
    )
    assert client.get("/api/v1/health-data/workouts", params=SRC, headers=h).json() == []


def test_filters_by_source_platform(client):
    tokens = _seed_user(client, "a@example.com")
    body = client.get(
        "/api/v1/health-data/summary",
        params={"source_platform": "android_health_connect"},
        headers=auth_headers(tokens),
    ).json()
    assert body["metrics"] == [] and body["workout_count"] == 0


def test_rejects_unknown_source_and_metric(client):
    tokens = register_user(client, "a@example.com")
    h = auth_headers(tokens)
    assert (
        client.get(
            "/api/v1/health-data/summary", params={"source_platform": "fitbit"}, headers=h
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/health-data/measurements",
            params={**SRC, "metric_type": "blood_glucose"},
            headers=h,
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/health-data/measurements",
            params={**SRC, "metric_type": "steps", "limit": 1000},
            headers=h,
        ).status_code
        == 422
    )
