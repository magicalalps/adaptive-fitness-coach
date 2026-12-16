"""trend-v1 — recent 7 days vs the 28 days before. See docs/ANALYTICS_METHODOLOGY.md.

Synthetic data only.
"""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.analytics.baselines import compute_stats
from app.analytics.daily_series import MeasurementRow
from app.analytics.trends import (
    MIN_RECENT_DAYS,
    MIN_REFERENCE_DAYS,
    classify,
    compute_trend,
    trend_windows,
)
from tests.conftest import auth_headers, register_user

UTC = ZoneInfo("UTC")
AS_OF = date(2026, 12, 8)
W = trend_windows(AS_OF)


def _rows(metric, values_by_day: dict[date, float], source="apple_healthkit"):
    return [
        MeasurementRow(
            metric_type=metric,
            value=v,
            source_platform=source,
            measured_at=datetime.combine(d, time.min, tzinfo=timezone.utc),
            ingested_at=None,
        )
        for d, v in values_by_day.items()
    ]


def _span(start: date, n: int, value):
    return {start + timedelta(days=i): (value(i) if callable(value) else value) for i in range(n)}


def _ref(n=28, value=lambda i: 60 + (i % 5)):  # 60..64, typical range 61-63
    return _span(W.reference_start, n, value)


def _recent(n=7, value=62.0):
    return _span(W.recent_start, n, value)


# --- windows -----------------------------------------------------------------


def test_windows_do_not_overlap_and_exclude_today():
    assert (W.recent_start, W.recent_end) == (date(2026, 12, 1), date(2026, 12, 7))
    assert (W.reference_start, W.reference_end) == (date(2026, 11, 3), date(2026, 11, 30))
    assert W.reference_end < W.recent_start
    assert W.recent_end < AS_OF


# --- classification ------------------------------------------------------------


def test_classify_against_typical_range():
    ref = compute_stats([60, 61, 62, 63, 64] * 4)
    assert (ref.p25, ref.p75) == (61, 63)
    assert classify(63.0, ref) == "in_line"  # boundary is inclusive
    assert classify(61.0, ref) == "in_line"
    assert classify(63.1, ref) == "above"
    assert classify(60.9, ref) == "below"


@pytest.mark.parametrize("recent_value,direction", [(62, "in_line"), (70, "above"), (55, "below")])
def test_direction(recent_value, direction):
    rows = _rows("resting_heart_rate", {**_ref(), **_recent(value=recent_value)})
    t = compute_trend(rows, "resting_heart_rate", AS_OF, UTC)
    assert t.status == "ok"
    assert t.direction == direction
    assert t.recent_median == recent_value
    assert t.change == round(recent_value - t.reference_stats.median, 1)


def test_change_pct():
    rows = _rows("steps", {**_ref(value=10000), **_recent(value=12000)})
    t = compute_trend(rows, "steps", AS_OF, UTC)
    assert (t.change, t.change_pct, t.direction) == (2000, 20.0, "above")


def test_recent_days_do_not_leak_into_reference():
    # A big recent change must be compared against the *prior* normal, unchanged by it.
    rows = _rows("steps", {**_ref(value=5000), **_recent(value=15000)})
    t = compute_trend(rows, "steps", AS_OF, UTC)
    assert t.reference_stats.median == 5000
    assert t.reference_stats.max == 5000


def test_recent_uses_median_so_one_odd_day_does_not_flip_it():
    recent = _recent(value=62.0)
    recent[W.recent_end] = 140.0
    t = compute_trend(_rows("resting_heart_rate", {**_ref(), **recent}), "resting_heart_rate", AS_OF, UTC)
    assert t.direction == "in_line"


# --- insufficient data -------------------------------------------------------


@pytest.mark.parametrize(
    "ref_days,recent_days,reason",
    [
        (MIN_REFERENCE_DAYS, MIN_RECENT_DAYS, None),
        (MIN_REFERENCE_DAYS - 1, MIN_RECENT_DAYS, "reference"),
        (MIN_REFERENCE_DAYS, MIN_RECENT_DAYS - 1, "recent"),
        (0, 0, "both"),
    ],
)
def test_insufficient_reasons(ref_days, recent_days, reason):
    rows = _rows("hrv", {**_ref(n=ref_days), **_recent(n=recent_days)})
    t = compute_trend(rows, "hrv", AS_OF, UTC)
    assert t.insufficient_reason == reason
    assert t.status == ("ok" if reason is None else "insufficient_data")
    if reason is not None:
        assert t.direction is None and t.change is None


def test_insufficient_reference_still_reports_recent_value():
    rows = _rows("hrv", {**_ref(n=5), **_recent(value=40)})
    t = compute_trend(rows, "hrv", AS_OF, UTC)
    assert t.insufficient_reason == "reference"
    assert t.recent_median == 40
    assert t.reference_stats is None


def test_daily_values_cover_both_windows_in_order():
    rows = _rows("steps", {**_ref(), **_recent(), AS_OF: 1})  # today ignored
    t = compute_trend(rows, "steps", AS_OF, UTC)
    days = [dv.day for dv in t.daily_values]
    assert days == sorted(days)
    assert len(days) == 35 and days[-1] == W.recent_end


# --- sources -------------------------------------------------------------------


def test_single_source_across_both_windows():
    apple = _rows("steps", {**_ref(value=10000), **_recent(value=10000)}, source="apple_healthkit")
    android = _rows("steps", _recent(value=2000), source="android_health_connect")
    t = compute_trend(apple + android, "steps", AS_OF, UTC)
    assert t.source_platform == "apple_healthkit"
    assert t.direction == "in_line"


def test_deterministic():
    rows = _rows("steps", {**_ref(value=lambda i: 4000 + 97 * i), **_recent(value=lambda i: 5000 + i)})
    assert compute_trend(rows, "steps", AS_OF, UTC) == compute_trend(list(reversed(rows)), "steps", AS_OF, UTC)


# --- API -------------------------------------------------------------------------


def test_trends_api(client):
    tokens = register_user(client, "a@example.com")
    h = auth_headers(tokens)
    assert client.get("/api/v1/analytics/trends").status_code == 401

    cid = client.post("/api/v1/wearable-connections", json={"platform": "apple_healthkit"}, headers=h).json()["id"]
    days = {**_ref(value=8000), **_recent(value=11000)}
    r = client.post(
        "/api/v1/sync/measurements",
        json={
            "connection_id": cid,
            "sync_type": "backfill",
            "measurements": [
                {
                    "metric_type": "steps",
                    "value": v,
                    "unit": "count",
                    "source_platform": "apple_healthkit",
                    "measured_at": datetime.combine(d, time.min, tzinfo=timezone.utc).isoformat(),
                    "original_source_id": f"steps:{d}",
                    "measurement_type": "measured",
                }
                for d, v in days.items()
            ],
        },
        headers=h,
    )
    assert r.status_code == 200

    body = client.get("/api/v1/analytics/trends", params={"as_of": str(AS_OF)}, headers=h).json()
    assert body["methodology_version"] == "trend-v1"
    assert (body["recent_start"], body["recent_end"]) == ("2026-12-01", "2026-12-07")
    assert (body["reference_start"], body["reference_end"]) == ("2026-11-03", "2026-11-30")
    by_metric = {t["metric_type"]: t for t in body["trends"]}
    steps = by_metric["steps"]
    assert steps["direction"] == "above"
    assert steps["change_pct"] == 37.5
    assert len(steps["daily_values"]) == 35
    assert by_metric["sleep_duration"]["insufficient_reason"] == "both"

    # another user sees nothing
    other = auth_headers(register_user(client, "b@example.com"))
    other_body = client.get("/api/v1/analytics/trends", params={"as_of": str(AS_OF)}, headers=other).json()
    assert all(t["recent_days_with_data"] == 0 and t["reference_days_with_data"] == 0 for t in other_body["trends"])

    assert client.get("/api/v1/analytics/trends", params={"as_of": "2999-01-01"}, headers=h).status_code == 422
