"""workout-v1 — weekly frequency and volume. See docs/ANALYTICS_METHODOLOGY.md.

Synthetic data only.
"""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.analytics.workouts import (
    MIN_TRACKED_DAYS_PER_WEEK,
    WorkoutRow,
    compute_workout_analytics,
    week_ranges,
)
from tests.conftest import auth_headers, register_user

UTC = ZoneInfo("UTC")
IST = ZoneInfo("Asia/Kolkata")
AS_OF = date(2026, 12, 8)
WEEKS = week_ranges(AS_OF)  # oldest → newest; WEEKS[-1] = Dec 1–7
SRC = "apple_healthkit"


def _w(day: date, minutes=30, kind="run", distance=5000.0, source=SRC, hour=7, n=[0]):
    n[0] += 1
    return WorkoutRow(
        id=f"w{n[0]}",
        source_platform=source,
        workout_type=kind,
        start_at=datetime.combine(day, time(hour), tzinfo=timezone.utc),
        duration_seconds=minutes * 60,
        distance_meters=distance,
    )


def _all_days_tracked():
    start, end = WEEKS[0][0], WEEKS[-1][1]
    return {start + timedelta(days=i) for i in range((end - start).days + 1)}


def _measure(result, name):
    return next(m for m in result.measures if m.measure == name)


def _weekly_workouts(counts_newest_last: list[int], minutes=30):
    """counts for the last len(counts) weeks; each workout on that week's first days."""
    rows = []
    for (start, _), count in zip(WEEKS[-len(counts_newest_last):], counts_newest_last):
        rows += [_w(start + timedelta(days=i), minutes=minutes) for i in range(count)]
    return rows


# --- weeks ---------------------------------------------------------------------


def test_eight_complete_weeks_ending_yesterday():
    assert len(WEEKS) == 8
    assert WEEKS[-1] == (date(2026, 12, 1), date(2026, 12, 7))
    assert WEEKS[0] == (date(2026, 10, 13), date(2026, 10, 19))
    assert all((e - s).days == 6 for s, e in WEEKS)
    assert all(WEEKS[i][1] + timedelta(days=1) == WEEKS[i + 1][0] for i in range(7))


def test_weekly_totals_and_by_type():
    s, _ = WEEKS[-1]
    rows = [
        _w(s, minutes=30, kind="run", distance=5000),
        _w(s + timedelta(days=2), minutes=20, kind="run", distance=3000),
        _w(s + timedelta(days=3), minutes=45, kind="strength", distance=None),
    ]
    r = compute_workout_analytics(rows, {SRC: _all_days_tracked()}, AS_OF, UTC)
    last = r.weeks[-1]
    assert last.workout_count == 3
    assert last.total_duration_minutes == 95
    assert last.total_distance_meters == 8000
    assert last.by_type["run"].count == 2 and last.by_type["run"].distance_meters == 8000
    assert last.by_type["strength"].duration_minutes == 45
    assert len(last.workout_ids) == 3


def test_today_excluded():
    rows = [_w(AS_OF)]
    r = compute_workout_analytics(rows, {SRC: _all_days_tracked()}, AS_OF, UTC)
    assert sum(w.workout_count for w in r.weeks) == 0


def test_workout_assigned_by_local_start_day():
    # 2026-11-30T20:00Z is 2026-12-01 01:30 in IST → belongs to the newest week in IST.
    row = WorkoutRow("x", SRC, "run", datetime(2026, 11, 30, 20, tzinfo=timezone.utc), 1800, 5000)
    tracked = {SRC: _all_days_tracked()}
    assert compute_workout_analytics([row], tracked, AS_OF, UTC).weeks[-2].workout_count == 1
    assert compute_workout_analytics([row], tracked, AS_OF, IST).weeks[-1].workout_count == 1


# --- coverage: "no workout" vs "not wearing the watch" ---------------------------------


def test_untracked_week_is_not_counted_as_zero():
    # 4 weeks: 3 workouts each in 3 weeks, and one week with no workouts and no watch data.
    rows = _weekly_workouts([3, 3, 0, 3])
    untracked_start, untracked_end = WEEKS[-2]
    tracked = {d for d in _all_days_tracked() if not (untracked_start <= d <= untracked_end)}
    r = compute_workout_analytics(rows, {SRC: tracked}, AS_OF, UTC)
    freq = _measure(r, "workouts_per_week")
    assert r.weeks[-2].covered is False
    assert freq.baseline_covered_weeks == 3
    assert freq.confidence == "moderate"
    assert freq.baseline_stats.median == 3  # not dragged down by a fake 0


def test_tracked_week_with_no_workouts_is_a_real_zero():
    rows = _weekly_workouts([3, 3, 0, 3])
    r = compute_workout_analytics(rows, {SRC: _all_days_tracked()}, AS_OF, UTC)
    freq = _measure(r, "workouts_per_week")
    assert r.weeks[-2].covered is True
    assert freq.baseline_covered_weeks == 4 and freq.confidence == "high"
    assert freq.baseline_stats.min == 0


@pytest.mark.parametrize("tracked_days,covered", [(MIN_TRACKED_DAYS_PER_WEEK - 1, False), (MIN_TRACKED_DAYS_PER_WEEK, True)])
def test_week_coverage_threshold(tracked_days, covered):
    s, _ = WEEKS[-1]
    tracked = {s + timedelta(days=i) for i in range(tracked_days)}
    r = compute_workout_analytics([], {SRC: tracked}, AS_OF, UTC)
    assert r.weeks[-1].covered is covered


def test_insufficient_when_fewer_than_three_covered_weeks():
    s2 = WEEKS[-2][0]
    s1 = WEEKS[-1][0]
    tracked = {s2 + timedelta(days=i) for i in range(7)} | {s1 + timedelta(days=i) for i in range(7)}
    r = compute_workout_analytics(_weekly_workouts([2, 2]), {SRC: tracked}, AS_OF, UTC)
    for m in r.measures:
        assert m.baseline_status == "insufficient_data"
        assert m.baseline_stats is None
        assert m.trend_insufficient_reason == "reference"
        assert m.recent_value is not None  # last week itself is known


def test_no_data_at_all():
    r = compute_workout_analytics([], {}, AS_OF, UTC)
    assert r.source_platform is None
    assert all(not w.covered for w in r.weeks)
    assert all(m.trend_insufficient_reason == "both" for m in r.measures)


# --- trend ---------------------------------------------------------------------------


def test_trend_compares_last_week_with_four_weeks_before():
    rows = _weekly_workouts([2, 2, 2, 2, 5])
    r = compute_workout_analytics(rows, {SRC: _all_days_tracked()}, AS_OF, UTC)
    freq = _measure(r, "workouts_per_week")
    assert freq.recent_value == 5
    assert freq.reference_stats.median == 2  # last week not included in its own reference
    assert freq.direction == "above"
    assert (freq.change, freq.change_pct) == (3, 150.0)

    mins = _measure(r, "minutes_per_week")
    assert mins.recent_value == 150 and mins.reference_stats.median == 60
    assert mins.direction == "above"


def test_trend_below_and_in_line():
    tracked = {SRC: _all_days_tracked()}
    below = compute_workout_analytics(_weekly_workouts([3, 4, 3, 4, 1]), tracked, AS_OF, UTC)
    assert _measure(below, "workouts_per_week").direction == "below"
    in_line = compute_workout_analytics(_weekly_workouts([3, 4, 3, 4, 3]), tracked, AS_OF, UTC)
    assert _measure(in_line, "workouts_per_week").direction == "in_line"


def test_recent_week_untracked_gives_no_trend():
    rows = _weekly_workouts([2, 2, 2, 2, 0])
    s, e = WEEKS[-1]
    tracked = {d for d in _all_days_tracked() if not (s <= d <= e)}
    freq = _measure(compute_workout_analytics(rows, {SRC: tracked}, AS_OF, UTC), "workouts_per_week")
    assert freq.trend_insufficient_reason == "recent"
    assert freq.direction is None and freq.recent_value is None


def test_zero_reference_median_gives_no_percentage():
    rows = _weekly_workouts([0, 0, 0, 0, 2])
    freq = _measure(compute_workout_analytics(rows, {SRC: _all_days_tracked()}, AS_OF, UTC), "workouts_per_week")
    assert freq.direction == "above" and freq.change == 2 and freq.change_pct is None


# --- sources -----------------------------------------------------------------------


def test_sources_never_mixed():
    apple = _weekly_workouts([2, 2, 2, 2, 2])
    android = [
        _w(WEEKS[-1][0], source="android_health_connect"),
    ]
    tracked = {SRC: _all_days_tracked(), "android_health_connect": _all_days_tracked()}
    r = compute_workout_analytics(apple + android, tracked, AS_OF, UTC)
    assert r.source_platform == SRC
    assert r.weeks[-1].workout_count == 2


def test_coverage_comes_from_the_chosen_source_only():
    rows = _weekly_workouts([2, 2, 2, 2])
    r = compute_workout_analytics(rows, {"android_health_connect": _all_days_tracked()}, AS_OF, UTC)
    assert all(not w.covered for w in r.weeks)


def test_deterministic():
    rows = _weekly_workouts([1, 3, 2, 4, 2])
    tracked = {SRC: _all_days_tracked()}
    a = compute_workout_analytics(rows, tracked, AS_OF, UTC)
    b = compute_workout_analytics(list(reversed(rows)), tracked, AS_OF, UTC)
    assert a.measures == b.measures
    assert [w.workout_ids for w in a.weeks] == [w.workout_ids for w in b.weeks]


# --- API -----------------------------------------------------------------------------


def test_workouts_api(client):
    tokens = register_user(client, "a@example.com")
    h = auth_headers(tokens)
    assert client.get("/api/v1/analytics/workouts").status_code == 401

    cid = client.post("/api/v1/wearable-connections", json={"platform": SRC}, headers=h).json()["id"]
    days = sorted(_all_days_tracked())[-35:]
    hr = [
        {
            "metric_type": "heart_rate",
            "value": 70,
            "unit": "bpm",
            "source_platform": SRC,
            "measured_at": datetime.combine(d, time(9), tzinfo=timezone.utc).isoformat(),
            "original_source_id": f"hr-{d}",
            "measurement_type": "measured",
        }
        for d in days
    ]
    assert client.post(
        "/api/v1/sync/measurements",
        json={"connection_id": cid, "sync_type": "backfill", "measurements": hr},
        headers=h,
    ).status_code == 200

    workouts = [
        {
            "source_platform": SRC,
            "original_source_id": f"wk-{i}",
            "workout_type": "run",
            "start_at": datetime.combine(s + timedelta(days=1), time(6), tzinfo=timezone.utc).isoformat(),
            "end_at": datetime.combine(s + timedelta(days=1), time(6, 30), tzinfo=timezone.utc).isoformat(),
            "duration_seconds": 1800,
            "distance_meters": 5000,
        }
        for i, (s, _) in enumerate(WEEKS[-5:])
    ]
    assert client.post(
        "/api/v1/sync/workouts",
        json={"connection_id": cid, "sync_type": "backfill", "workouts": workouts},
        headers=h,
    ).status_code == 200

    body = client.get("/api/v1/analytics/workouts", params={"as_of": str(AS_OF)}, headers=h).json()
    assert body["methodology_version"] == "workout-v2"
    assert len(body["weeks"]) == 8
    assert [w["covered"] for w in body["weeks"]] == [False, False, False, True, True, True, True, True]
    freq = next(m for m in body["measures"] if m["measure"] == "workouts_per_week")
    assert freq["confidence"] == "high"
    assert freq["baseline_stats"]["median"] == 1
    assert freq["direction"] == "in_line"
    assert body["weeks"][-1]["by_type"]["run"]["distance_meters"] == 5000

    other = auth_headers(register_user(client, "b@example.com"))
    other_body = client.get("/api/v1/analytics/workouts", params={"as_of": str(AS_OF)}, headers=other).json()
    assert other_body["source_platform"] is None
    assert all(w["workout_count"] == 0 for w in other_body["weeks"])
