"""Personal baseline computation — methodology `baseline-v1`.

Pure functions — no DB access. Every constant here is documented in
docs/ANALYTICS_METHODOLOGY.md; changing one requires bumping
METHODOLOGY_VERSION.
"""

import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from app.analytics.daily_series import (
    DailyValue,
    MeasurementRow,
    build_daily_series,
    choose_source,
)

METHODOLOGY_VERSION = "baseline-v1"
WINDOW_DAYS = 28
MIN_DAYS_FOR_BASELINE = 14
MIN_DAYS_FOR_HIGH_CONFIDENCE = 21
MAD_TO_SD = 1.4826

BASELINE_METRICS: dict[str, str] = {
    "resting_heart_rate": "bpm",
    "hrv": "ms",
    "sleep_duration": "minute",
    "steps": "count",
}


@dataclass(frozen=True)
class BaselineStats:
    median: float
    p25: float
    p75: float
    mean: float
    robust_sd: float
    min: float
    max: float


@dataclass
class BaselineResult:
    metric_type: str
    unit: str
    window_start: date
    window_end: date
    days_with_data: int
    coverage_pct: float
    status: str  # "established" | "insufficient_data"
    confidence: str | None  # "high" | "moderate" | None
    source_platform: str | None
    stats: BaselineStats | None
    daily_values: list[DailyValue] = field(default_factory=list)
    methodology_version: str = METHODOLOGY_VERSION
    window_days: int = WINDOW_DAYS
    min_days_required: int = MIN_DAYS_FOR_BASELINE


def baseline_window(as_of: date) -> tuple[date, date]:
    """28 complete days ending the day before `as_of` (today is excluded)."""
    end = as_of - timedelta(days=1)
    return end - timedelta(days=WINDOW_DAYS - 1), end


def _r(x: float) -> float:
    return round(x, 1)


def compute_stats(values: list[float]) -> BaselineStats:
    median = statistics.median(values)
    if len(values) >= 2:
        p25, _, p75 = statistics.quantiles(values, n=4, method="inclusive")
    else:
        p25 = p75 = values[0]
    mad = statistics.median(abs(v - median) for v in values)
    return BaselineStats(
        median=_r(median),
        p25=_r(p25),
        p75=_r(p75),
        mean=_r(statistics.fmean(values)),
        robust_sd=_r(MAD_TO_SD * mad),
        min=_r(min(values)),
        max=_r(max(values)),
    )


def confidence_for(days_with_data: int) -> tuple[str, str | None]:
    if days_with_data < MIN_DAYS_FOR_BASELINE:
        return "insufficient_data", None
    if days_with_data < MIN_DAYS_FOR_HIGH_CONFIDENCE:
        return "established", "moderate"
    return "established", "high"


def compute_baseline(
    rows: list[MeasurementRow], metric_type: str, as_of: date, tz: ZoneInfo
) -> BaselineResult:
    if metric_type not in BASELINE_METRICS:
        raise ValueError(f"metric not supported by {METHODOLOGY_VERSION}: {metric_type}")

    start, end = baseline_window(as_of)
    series_by_source = build_daily_series(rows, metric_type, tz)
    source = choose_source(series_by_source, start, end)

    daily = (
        sorted(
            (dv for d, dv in series_by_source[source].items() if start <= d <= end),
            key=lambda dv: dv.day,
        )
        if source
        else []
    )
    days = len(daily)
    status, confidence = confidence_for(days)

    return BaselineResult(
        metric_type=metric_type,
        unit=BASELINE_METRICS[metric_type],
        window_start=start,
        window_end=end,
        days_with_data=days,
        coverage_pct=_r(days / WINDOW_DAYS * 100),
        status=status,
        confidence=confidence,
        source_platform=source,
        stats=compute_stats([dv.value for dv in daily]) if status == "established" else None,
        daily_values=daily,
    )
