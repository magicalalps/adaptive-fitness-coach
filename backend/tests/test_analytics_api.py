"""GET /api/v1/analytics/baselines and profile timezone validation. Synthetic data only."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.analytics import service as analytics_service
from tests.conftest import auth_headers, register_user

IST = ZoneInfo("Asia/Kolkata")
AS_OF = date(2026, 12, 8)


def _connect(client, tokens):
    return client.post(
        "/api/v1/wearable-connections", json={"platform": "apple_healthkit"}, headers=auth_headers(tokens)
    ).json()["id"]


def _sync(client, tokens, cid, measurements):
    r = client.post(
        "/api/v1/sync/measurements",
        json={"connection_id": cid, "sync_type": "backfill", "measurements": measurements},
        headers=auth_headers(tokens),
    )
    assert r.status_code == 200, r.text
    assert r.json()["rejected_count"] == 0, r.json()


def _m(metric, value, unit, when: datetime, sid):
    return {
        "metric_type": metric,
        "value": value,
        "unit": unit,
        "source_platform": "apple_healthkit",
        "measured_at": when.isoformat(),
        "original_source_id": sid,
        "measurement_type": "measured",
    }


def _ist_midnight(d):
    return datetime.combine(d, time.min, tzinfo=IST)


def _seed(client, tokens, steps_days=28, sleep_days=7, rhr_days=16):
    cid = _connect(client, tokens)
    end = AS_OF - timedelta(days=1)
    ms = []
    for i in range(steps_days):
        d = end - timedelta(days=i)
        ms.append(_m("steps", 8000 + i * 10, "count", _ist_midnight(d), f"steps:{d}"))
    for i in range(sleep_days):
        d = end - timedelta(days=i)
        ms.append(_m("sleep_duration", 420, "minute", _ist_midnight(d) + timedelta(hours=12), f"sleep:{d}"))
    for i in range(rhr_days):
        d = end - timedelta(days=i)
        ms.append(_m("resting_heart_rate", 60, "bpm", _ist_midnight(d) + timedelta(hours=7), f"rhr-{d}"))
    # Today's partial steps must not count.
    ms.append(_m("steps", 300, "count", _ist_midnight(AS_OF), f"steps:{AS_OF}"))
    _sync(client, tokens, cid, ms)


def _set_tz(client, tokens, tz="Asia/Kolkata"):
    r = client.patch("/api/v1/users/me", json={"timezone": tz}, headers=auth_headers(tokens))
    assert r.status_code == 200, r.text


def _get(client, tokens, **params):
    return client.get("/api/v1/analytics/baselines", params=params, headers=auth_headers(tokens))


def _by_metric(body):
    return {b["metric_type"]: b for b in body["baselines"]}


def test_requires_auth(client):
    assert client.get("/api/v1/analytics/baselines").status_code == 401


def test_baselines_reflect_coverage(client):
    tokens = register_user(client, "a@example.com")
    _set_tz(client, tokens)
    _seed(client, tokens)

    r = _get(client, tokens, as_of=str(AS_OF))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["methodology_version"] == "baseline-v1"
    assert body["timezone"] == "Asia/Kolkata"
    assert (body["window_start"], body["window_end"]) == ("2026-11-10", "2026-12-07")

    b = _by_metric(body)
    assert set(b) == {"resting_heart_rate", "hrv", "sleep_duration", "steps"}

    steps = b["steps"]
    assert steps["status"] == "established" and steps["confidence"] == "high"
    assert steps["days_with_data"] == 28
    assert steps["stats"]["median"] == 8135.0  # median of 8000..8270 step 10
    assert "2026-12-08" not in [d["date"] for d in steps["daily_values"]]  # today excluded

    rhr = b["resting_heart_rate"]
    assert rhr["confidence"] == "moderate" and rhr["stats"]["median"] == 60

    sleep = b["sleep_duration"]
    assert sleep["status"] == "insufficient_data"
    assert sleep["stats"] is None
    assert sleep["days_with_data"] == 7 and sleep["min_days_required"] == 14
    assert len(sleep["daily_values"]) == 7

    assert b["hrv"]["days_with_data"] == 0


def test_default_as_of_is_today_in_user_timezone(client, monkeypatch):
    tokens = register_user(client, "a@example.com")
    _set_tz(client, tokens)
    monkeypatch.setattr(analytics_service, "today_in", lambda tz: AS_OF)
    body = _get(client, tokens).json()
    assert body["as_of"] == str(AS_OF)


def test_future_as_of_rejected(client):
    tokens = register_user(client, "a@example.com")
    assert _get(client, tokens, as_of="2999-01-01").status_code == 422


def test_cannot_see_other_users_baselines(client):
    owner = register_user(client, "owner@example.com")
    _set_tz(client, owner)
    _seed(client, owner)
    other = register_user(client, "other@example.com")
    _set_tz(client, other)
    body = _get(client, other, as_of=str(AS_OF)).json()
    assert all(b["days_with_data"] == 0 for b in body["baselines"])


def test_profile_timezone_must_be_iana(client):
    tokens = register_user(client, "a@example.com")
    r = client.patch("/api/v1/users/me", json={"timezone": "Mars/Olympus"}, headers=auth_headers(tokens))
    assert r.status_code == 422
    r = client.patch("/api/v1/users/me", json={"timezone": "Asia/Kolkata"}, headers=auth_headers(tokens))
    assert r.json()["timezone"] == "Asia/Kolkata"
