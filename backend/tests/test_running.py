"""Overlapping-duplicate workouts, workout-v2, and running-v1 pace.
See docs/ANALYTICS_METHODOLOGY.md. Synthetic data only.
"""

import statistics
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.analytics.running import (
    MAX_PLAUSIBLE_PACE_S_PER_KM,
    MIN_PLAUSIBLE_PACE_S_PER_KM,
    classify_pace,
    compute_running,
    pace_s_per_km,
    run_windows,
)
from app.analytics.baselines import compute_stats
from app.analytics.workout_dedup import are_duplicates, dedupe_overlapping
from app.analytics.workouts import WorkoutRow, compute_workout_analytics, week_ranges
from tests.conftest import auth_headers, register_user

UTC = ZoneInfo("UTC")
AS_OF = date(2026, 12, 8)
SRC = "apple_healthkit"
_n = [0]


def _w(day: date, start=time(7), minutes=30.0, km=5.0, kind="run", source=SRC, wid=None, hr=None):
    _n[0] += 1
    return WorkoutRow(
        id=wid or f"w{_n[0]:04d}",
        source_platform=source,
        workout_type=kind,
        start_at=datetime.combine(day, start, tzinfo=timezone.utc),
        duration_seconds=minutes * 60,
        distance_meters=km * 1000 if km is not None else None,
        average_heart_rate_bpm=hr,
    )


def _pace(min_per_km: float, day: date, km=5.0, **kw):
    return _w(day, minutes=min_per_km * km, km=km, **kw)


YESTERDAY = AS_OF - timedelta(days=1)

# --- overlapping duplicates ---------------------------------------------------------


def test_containing_record_keeps_the_faster_run():
    """A 60-min record containing a 30-min run of ~the same distance (synthetic)."""
    d = date(2026, 12, 5)
    outer = _w(d, start=time(7, 0), minutes=60, km=5.2, wid="outer")
    inner = _w(d, start=time(7, 20), minutes=30, km=5.0, wid="inner")
    assert are_duplicates(outer, inner)
    kept, excluded = dedupe_overlapping([outer, inner])
    assert [w.id for w in kept] == ["inner"]
    assert excluded == {"outer": "inner"}


def test_small_overlap_is_not_a_duplicate():
    d = YESTERDAY
    a = _w(d, start=time(7, 0), minutes=30)
    b = _w(d, start=time(7, 25), minutes=30)  # 5 min overlap < 50% of 30
    assert not are_duplicates(a, b)
    assert len(dedupe_overlapping([a, b])[0]) == 2


def test_half_overlap_boundary_is_a_duplicate():
    d = YESTERDAY
    a = _w(d, start=time(7, 0), minutes=30)
    b = _w(d, start=time(7, 15), minutes=30)  # exactly 15 min = 50%
    assert are_duplicates(a, b)


def test_different_types_or_sources_are_never_duplicates():
    d = YESTERDAY
    assert not are_duplicates(_w(d, kind="run"), _w(d, kind="walk"))
    assert not are_duplicates(_w(d), _w(d, source="android_health_connect"))


def test_without_distance_longest_is_kept():
    d = YESTERDAY
    short = _w(d, minutes=30, km=None, kind="strength", wid="short")
    long = _w(d, minutes=45, km=None, kind="strength", wid="long")
    kept, excluded = dedupe_overlapping([short, long])
    assert [w.id for w in kept] == ["long"] and excluded == {"short": "long"}


def test_chain_of_three_overlaps_becomes_one_session():
    d = YESTERDAY
    a = _w(d, start=time(7, 0), minutes=30, km=5)
    b = _w(d, start=time(7, 10), minutes=30, km=5)
    c = _w(d, start=time(7, 20), minutes=30, km=6)  # fastest
    kept, excluded = dedupe_overlapping([a, b, c])
    assert [w.id for w in kept] == [c.id]
    assert set(excluded) == {a.id, b.id}


def test_dedupe_is_order_independent():
    d = YESTERDAY
    rows = [_w(d, start=time(7, 0), minutes=30, km=5), _w(d, start=time(7, 0), minutes=30, km=5)]
    assert dedupe_overlapping(rows) == dedupe_overlapping(list(reversed(rows)))


# --- workout-v2 counts the session once ------------------------------------------------


def test_workout_v2_counts_duplicate_session_once():
    weeks = week_ranges(AS_OF)
    s, e = weeks[-1]
    tracked = {SRC: {s + timedelta(days=i) for i in range(7)}}
    rows = [
        _w(s, start=time(7, 0), minutes=60, km=5.2, wid="outer"),
        _w(s, start=time(7, 20), minutes=30, km=5.0, wid="inner"),
        _w(s + timedelta(days=2), minutes=30, km=5),
    ]
    r = compute_workout_analytics(rows, tracked, AS_OF, UTC)
    last = r.weeks[-1]
    assert r.methodology_version == "workout-v2"
    assert last.workout_count == 2
    assert last.total_duration_minutes == 60
    assert last.duplicates_excluded == {"outer": "inner"}
    assert "outer" not in last.workout_ids


# --- pace ----------------------------------------------------------------------------------


def test_pace_formula():
    assert pace_s_per_km(5000, 1500) == 300  # 25 min for 5 km = 5:00 /km
    assert pace_s_per_km(None, 1500) is None
    assert pace_s_per_km(0, 1500) is None


def test_classify_pace_lower_is_faster():
    ref = compute_stats([300, 310, 320, 330, 340])  # p25 310, p75 330
    assert classify_pace(305, ref) == "faster"
    assert classify_pace(335, ref) == "slower"
    assert classify_pace(310, ref) == "in_line" and classify_pace(330, ref) == "in_line"


def test_windows():
    w = run_windows(AS_OF)
    assert w.end == YESTERDAY
    assert w.recent_start == date(2026, 11, 24)
    assert (w.reference_start, w.reference_end) == (date(2026, 10, 27), date(2026, 11, 23))
    assert w.baseline_start == date(2026, 11, 10)
    assert w.list_start == date(2026, 10, 13)


@pytest.mark.parametrize(
    "km,min_per_km,reason",
    [
        (0.9, 6.0, "too_short"),
        (5.0, MIN_PLAUSIBLE_PACE_S_PER_KM / 60 - 0.1, "implausible_pace"),
        (5.0, MAX_PLAUSIBLE_PACE_S_PER_KM / 60 + 0.1, "implausible_pace"),
        (5.0, 6.0, None),
    ],
)
def test_exclusion_reasons(km, min_per_km, reason):
    r = compute_running([_pace(min_per_km, YESTERDAY, km=km)], AS_OF, UTC)
    assert r.runs[0].excluded_reason == reason
    assert r.runs[0].included is (reason is None)


def test_run_without_distance_is_listed_but_excluded():
    r = compute_running([_w(YESTERDAY, km=None)], AS_OF, UTC)
    assert r.runs[0].excluded_reason == "no_distance"


def test_non_runs_ignored_and_today_excluded():
    rows = [_pace(6, YESTERDAY, kind="walk"), _pace(6, AS_OF)]
    assert compute_running(rows, AS_OF, UTC).runs == []


@pytest.mark.parametrize("n,status,conf", [(2, "insufficient_data", None), (3, "established", "moderate"), (6, "established", "high")])
def test_baseline_confidence_by_run_count(n, status, conf):
    rows = [_pace(6.0 + i * 0.1, YESTERDAY - timedelta(days=i)) for i in range(n)]
    r = compute_running(rows, AS_OF, UTC)
    assert (r.baseline_status, r.confidence, r.baseline_runs) == (status, conf, n)
    if conf:
        expected = statistics.median(pace_s_per_km(5000, (6.0 + i * 0.1) * 5 * 60) for i in range(n))
        assert r.baseline_stats.median == round(expected, 1)


def test_baseline_ignores_excluded_runs():
    good = [_pace(6, YESTERDAY - timedelta(days=i)) for i in range(3)]
    bad = [_pace(20, YESTERDAY - timedelta(days=5))]
    r = compute_running(good + bad, AS_OF, UTC)
    assert r.baseline_runs == 3 and r.baseline_stats.median == 360


def test_trend_faster():
    w = run_windows(AS_OF)
    ref = [_pace(6.5 + 0.1 * i, w.reference_start + timedelta(days=3 * i)) for i in range(5)]
    recent = [_pace(5.5, w.recent_start + timedelta(days=i * 4)) for i in range(3)]
    r = compute_running(ref + recent, AS_OF, UTC)
    assert r.direction == "faster"
    assert r.recent_median_pace == 330
    assert r.change_s_per_km < 0


def test_trend_insufficient_reasons():
    w = run_windows(AS_OF)
    only_recent = [_pace(6, w.recent_start + timedelta(days=i)) for i in range(3)]
    r = compute_running(only_recent, AS_OF, UTC)
    assert r.trend_insufficient_reason == "reference" and r.recent_median_pace == 360
    assert compute_running([], AS_OF, UTC).trend_insufficient_reason == "both"


def test_duplicate_run_excluded_from_pace():
    d = YESTERDAY
    rows = [
        _w(d, start=time(7, 0), minutes=60, km=5.2, wid="outer"),
        _w(d, start=time(7, 20), minutes=30, km=5.0, wid="inner"),
    ]
    r = compute_running(rows, AS_OF, UTC)
    by_id = {e.id: e for e in r.runs}
    assert by_id["outer"].excluded_reason == "duplicate" and by_id["outer"].duplicate_of == "inner"
    assert by_id["inner"].included


def test_single_source():
    rows = [_pace(6, YESTERDAY - timedelta(days=i)) for i in range(3)] + [
        _pace(4, YESTERDAY, source="android_health_connect")
    ]
    r = compute_running(rows, AS_OF, UTC)
    assert r.source_platform == SRC and len(r.runs) == 3


# --- API --------------------------------------------------------------------------------------


def test_running_api(client):
    tokens = register_user(client, "a@example.com")
    h = auth_headers(tokens)
    assert client.get("/api/v1/analytics/running").status_code == 401
    cid = client.post("/api/v1/wearable-connections", json={"platform": SRC}, headers=h).json()["id"]

    def wk(i, day, start, minutes, km):
        s = datetime.combine(day, start, tzinfo=timezone.utc)
        return {
            "source_platform": SRC,
            "original_source_id": f"run-{i}",
            "workout_type": "run",
            "start_at": s.isoformat(),
            "end_at": (s + timedelta(minutes=minutes)).isoformat(),
            "duration_seconds": minutes * 60,
            "distance_meters": km * 1000,
        }

    workouts = [wk(i, YESTERDAY - timedelta(days=2 * i), time(6), 30, 5) for i in range(3)]
    workouts.append(wk(9, YESTERDAY, time(5, 40), 60, 5.1))  # overlaps run-0 → duplicate
    assert client.post(
        "/api/v1/sync/workouts",
        json={"connection_id": cid, "sync_type": "backfill", "workouts": workouts},
        headers=h,
    ).status_code == 200

    body = client.get("/api/v1/analytics/running", params={"as_of": str(AS_OF)}, headers=h).json()
    assert body["methodology_version"] == "running-v1"
    assert body["baseline_runs"] == 3
    assert body["baseline_stats"]["median"] == 360
    assert body["confidence"] == "moderate"
    assert sum(1 for r in body["runs"] if r["excluded_reason"] == "duplicate") == 1

    other = auth_headers(register_user(client, "b@example.com"))
    assert client.get("/api/v1/analytics/running", params={"as_of": str(AS_OF)}, headers=other).json()["runs"] == []
