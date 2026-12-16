"""baseline-v1 pure computation — see docs/ANALYTICS_METHODOLOGY.md.

Synthetic data only.
"""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.analytics.baselines import (
    MIN_DAYS_FOR_BASELINE,
    MIN_DAYS_FOR_HIGH_CONFIDENCE,
    baseline_window,
    compute_baseline,
    compute_stats,
)
from app.analytics.daily_series import MeasurementRow, build_daily_series

UTC = ZoneInfo("UTC")
IST = ZoneInfo("Asia/Kolkata")
AS_OF = date(2026, 12, 8)
WINDOW_START, WINDOW_END = date(2026, 11, 10), date(2026, 12, 7)


def _row(metric, value, measured_at, source="apple_healthkit", ingested_at=None):
    return MeasurementRow(
        metric_type=metric,
        value=value,
        source_platform=source,
        measured_at=measured_at,
        ingested_at=ingested_at,
    )


def _daily_total_rows(metric, days, value=lambda i: 8000 + i, source="apple_healthkit", tz=UTC):
    """One row per local day at local midnight, like the phone uploads them."""
    return [
        _row(metric, value(i), datetime.combine(d, datetime.min.time(), tzinfo=tz).astimezone(timezone.utc), source)
        for i, d in enumerate(days)
    ]


def _window_days(n):
    """The last n days of the window (ending yesterday)."""
    return [WINDOW_END - timedelta(days=i) for i in range(n)]


# --- window ---------------------------------------------------------------


def test_window_is_28_complete_days_ending_yesterday():
    assert baseline_window(AS_OF) == (WINDOW_START, WINDOW_END)
    assert (WINDOW_END - WINDOW_START).days + 1 == 28


def test_today_and_days_before_window_are_excluded():
    days = _window_days(14) + [AS_OF, WINDOW_START - timedelta(days=1)]
    result = compute_baseline(_daily_total_rows("steps", days), "steps", AS_OF, UTC)
    assert result.days_with_data == 14
    assert all(WINDOW_START <= dv.day <= WINDOW_END for dv in result.daily_values)


# --- coverage thresholds (insufficient coverage edge case) ------------------


@pytest.mark.parametrize(
    "n_days,status,confidence",
    [
        (0, "insufficient_data", None),
        (7, "insufficient_data", None),
        (MIN_DAYS_FOR_BASELINE - 1, "insufficient_data", None),
        (MIN_DAYS_FOR_BASELINE, "established", "moderate"),
        (MIN_DAYS_FOR_HIGH_CONFIDENCE - 1, "established", "moderate"),
        (MIN_DAYS_FOR_HIGH_CONFIDENCE, "established", "high"),
        (28, "established", "high"),
    ],
)
def test_coverage_thresholds(n_days, status, confidence):
    result = compute_baseline(_daily_total_rows("steps", _window_days(n_days)), "steps", AS_OF, UTC)
    assert result.status == status
    assert result.confidence == confidence
    assert result.days_with_data == n_days
    assert result.coverage_pct == round(n_days / 28 * 100, 1)


def test_insufficient_data_returns_no_numbers_but_keeps_daily_values():
    result = compute_baseline(_daily_total_rows("sleep_duration", _window_days(7), value=lambda i: 420), "sleep_duration", AS_OF, UTC)
    assert result.stats is None
    assert len(result.daily_values) == 7  # still visible to the user


def test_no_data_at_all():
    result = compute_baseline([], "hrv", AS_OF, UTC)
    assert result.status == "insufficient_data"
    assert result.source_platform is None
    assert result.daily_values == []


# --- statistics -------------------------------------------------------------


def test_stats_known_values():
    s = compute_stats([1, 2, 3, 4, 5, 6, 7, 8, 9])
    assert (s.median, s.p25, s.p75, s.mean, s.min, s.max) == (5, 3, 7, 5, 1, 9)
    # MAD = median(|x-5|) = median(4,3,2,1,0,1,2,3,4) = 2 → 1.4826*2
    assert s.robust_sd == 3.0


def test_one_outlier_day_barely_moves_the_baseline():
    normal = [60.0] * 20
    s_clean = compute_stats(normal + [61.0])
    s_outlier = compute_stats(normal + [140.0])
    assert s_outlier.median == s_clean.median == 60.0
    assert s_outlier.robust_sd == s_clean.robust_sd == 0.0
    assert s_outlier.mean > s_clean.mean  # mean is affected; that's why median is the baseline


def test_deterministic():
    rows = _daily_total_rows("steps", _window_days(20), value=lambda i: 5000 + 137 * i)
    assert compute_baseline(rows, "steps", AS_OF, UTC) == compute_baseline(list(reversed(rows)), "steps", AS_OF, UTC)


# --- point metrics: median per local day, timezone handling ----------------


def test_point_metric_uses_median_of_the_day():
    day = WINDOW_END
    rows = [
        _row("hrv", v, datetime(day.year, day.month, day.day, h, tzinfo=timezone.utc))
        for v, h in [(40, 1), (55, 6), (90, 12)]
    ]
    series = build_daily_series(rows, "hrv", UTC)["apple_healthkit"]
    assert series[day].value == 55
    assert series[day].sample_count == 3


def test_point_readings_grouped_by_local_day_not_utc():
    # 2026-12-06T20:00Z is 2026-12-07 01:30 in IST: a different local day.
    rows = [
        _row("resting_heart_rate", 58, datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)),
        _row("resting_heart_rate", 62, datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc)),
    ]
    utc_days = build_daily_series(rows, "resting_heart_rate", UTC)["apple_healthkit"]
    ist_days = build_daily_series(rows, "resting_heart_rate", IST)["apple_healthkit"]
    assert set(utc_days) == {date(2026, 12, 6)}
    assert set(ist_days) == {date(2026, 12, 6), date(2026, 12, 7)}


def test_daily_totals_keyed_at_local_midnight_land_on_the_right_day():
    # Phone in IST uploads steps for 2026-12-07 at local midnight = 2026-12-06T18:30Z.
    rows = _daily_total_rows("steps", [date(2026, 12, 7)], tz=IST)
    assert rows[0].measured_at == datetime(2026, 12, 6, 18, 30, tzinfo=timezone.utc)
    assert set(build_daily_series(rows, "steps", IST)["apple_healthkit"]) == {date(2026, 12, 7)}


def test_naive_datetimes_from_sqlite_are_treated_as_utc():
    rows = [_row("hrv", 50, datetime(2026, 12, 6, 20, 0))]  # naive
    assert set(build_daily_series(rows, "hrv", IST)["apple_healthkit"]) == {date(2026, 12, 7)}


# --- duplicates / timezone change / late-arriving data ----------------------


def test_two_daily_totals_on_same_day_freshest_wins():
    day = WINDOW_END
    t0 = datetime(2026, 12, 8, 1, tzinfo=timezone.utc)
    rows = [
        _row("steps", 4000, datetime(2026, 12, 7, 0, tzinfo=timezone.utc), ingested_at=t0),
        _row("steps", 9000, datetime(2026, 12, 7, 5, tzinfo=timezone.utc), ingested_at=t0 + timedelta(hours=3)),
    ]
    dv = build_daily_series(rows, "steps", UTC)["apple_healthkit"][day]
    assert dv.value == 9000
    assert dv.sample_count == 2


def test_late_arriving_data_is_included_on_recompute():
    rows = _daily_total_rows("steps", _window_days(13))
    assert compute_baseline(rows, "steps", AS_OF, UTC).status == "insufficient_data"
    late = _daily_total_rows("steps", [WINDOW_START])  # a backfilled older day
    assert compute_baseline(rows + late, "steps", AS_OF, UTC).status == "established"


# --- conflicting sources ---------------------------------------------------


def test_sources_are_never_mixed_source_with_most_days_wins():
    apple = _daily_total_rows("steps", _window_days(20), value=lambda i: 10000, source="apple_healthkit")
    android = _daily_total_rows("steps", _window_days(15), value=lambda i: 3000, source="android_health_connect")
    result = compute_baseline(apple + android, "steps", AS_OF, UTC)
    assert result.source_platform == "apple_healthkit"
    assert result.stats.median == 10000
    assert {dv.value for dv in result.daily_values} == {10000}


def test_source_tie_broken_alphabetically():
    a = _daily_total_rows("steps", _window_days(14), source="apple_healthkit")
    b = _daily_total_rows("steps", _window_days(14), source="android_health_connect")
    assert compute_baseline(a + b, "steps", AS_OF, UTC).source_platform == "android_health_connect"


def test_other_metrics_ignored_and_unsupported_metric_rejected():
    rows = _daily_total_rows("distance", _window_days(28))
    assert compute_baseline(rows, "steps", AS_OF, UTC).days_with_data == 0
    with pytest.raises(ValueError):
        compute_baseline(rows, "vo2_max", AS_OF, UTC)
