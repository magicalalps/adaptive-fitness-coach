"""Recent-vs-normal trends — methodology `trend-v1`.

Pure functions — no DB access. Every constant here is documented in
docs/ANALYTICS_METHODOLOGY.md; changing one requires bumping
METHODOLOGY_VERSION.
"""

import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from app.analytics.baselines import (
    BASELINE_METRICS,
    MIN_DAYS_FOR_BASELINE,
    WINDOW_DAYS,
    BaselineStats,
    compute_stats,
)
from app.analytics.daily_series import (
    DailyValue,
    MeasurementRow,
    build_daily_series,
    choose_source,
)

METHODOLOGY_VERSION = "trend-v1"
RECENT_DAYS = 7
MIN_RECENT_DAYS = 4
REFERENCE_DAYS = WINDOW_DAYS  # 28, same as baseline-v1
MIN_REFERENCE_DAYS = MIN_DAYS_FOR_BASELINE  # 14, same as baseline-v1

TREND_METRICS = BASELINE_METRICS


@dataclass(frozen=True)
class TrendWindows:
    recent_start: date
    recent_end: date
    reference_start: date
    reference_end: date


@dataclass
class TrendResult:
    metric_type: str
    unit: str
    status: str  # "ok" | "insufficient_data"
    insufficient_reason: str | None  # "recent" | "reference" | "both" | None
    direction: str | None  # "above" | "below" | "in_line" | None
    source_platform: str | None
    recent_median: float | None
    recent_days_with_data: int
    reference_days_with_data: int
    reference_stats: BaselineStats | None
    change: float | None  # recent_median - reference median
    change_pct: float | None
    daily_values: list[DailyValue] = field(default_factory=list)  # reference + recent windows
    methodology_version: str = METHODOLOGY_VERSION
    min_recent_days: int = MIN_RECENT_DAYS
    min_reference_days: int = MIN_REFERENCE_DAYS


def trend_windows(as_of: date) -> TrendWindows:
    """Recent = 7 complete days ending yesterday; reference = the 28 days before that.
    The windows never overlap, so a recent change can't dilute its own reference."""
    recent_end = as_of - timedelta(days=1)
    recent_start = recent_end - timedelta(days=RECENT_DAYS - 1)
    reference_end = recent_start - timedelta(days=1)
    reference_start = reference_end - timedelta(days=REFERENCE_DAYS - 1)
    return TrendWindows(recent_start, recent_end, reference_start, reference_end)


def classify(recent_median: float, reference: BaselineStats) -> str:
    if recent_median > reference.p75:
        return "above"
    if recent_median < reference.p25:
        return "below"
    return "in_line"


def compute_trend(
    rows: list[MeasurementRow], metric_type: str, as_of: date, tz: ZoneInfo
) -> TrendResult:
    if metric_type not in TREND_METRICS:
        raise ValueError(f"metric not supported by {METHODOLOGY_VERSION}: {metric_type}")

    w = trend_windows(as_of)
    series_by_source = build_daily_series(rows, metric_type, tz)
    # One source across both windows, so recent and reference are comparable.
    source = choose_source(series_by_source, w.reference_start, w.recent_end)
    days = series_by_source.get(source, {}) if source else {}

    def in_range(start: date, end: date) -> list[DailyValue]:
        return sorted((dv for d, dv in days.items() if start <= d <= end), key=lambda dv: dv.day)

    recent = in_range(w.recent_start, w.recent_end)
    reference = in_range(w.reference_start, w.reference_end)

    recent_ok = len(recent) >= MIN_RECENT_DAYS
    reference_ok = len(reference) >= MIN_REFERENCE_DAYS
    reason = {
        (True, True): None,
        (False, True): "recent",
        (True, False): "reference",
        (False, False): "both",
    }[(recent_ok, reference_ok)]

    recent_median = round(statistics.median(dv.value for dv in recent), 1) if recent_ok else None
    ref_stats = compute_stats([dv.value for dv in reference]) if reference_ok else None

    direction = change = change_pct = None
    if recent_median is not None and ref_stats is not None:
        direction = classify(recent_median, ref_stats)
        change = round(recent_median - ref_stats.median, 1)
        change_pct = round(change / ref_stats.median * 100, 1) if ref_stats.median else None

    return TrendResult(
        metric_type=metric_type,
        unit=TREND_METRICS[metric_type],
        status="ok" if reason is None else "insufficient_data",
        insufficient_reason=reason,
        direction=direction,
        source_platform=source,
        recent_median=recent_median,
        recent_days_with_data=len(recent),
        reference_days_with_data=len(reference),
        reference_stats=ref_stats,
        change=change,
        change_pct=change_pct,
        daily_values=reference + recent,
    )
