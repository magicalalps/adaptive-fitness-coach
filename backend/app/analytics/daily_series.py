"""Turn stored measurement rows into one value per local day, per source.

Pure functions — no DB access. See docs/ANALYTICS_METHODOLOGY.md
("Day boundaries", "Multiple sources").
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

# How each baselined metric collapses to one value per day.
POINT_METRICS = frozenset({"resting_heart_rate", "hrv"})  # median of the day's readings
DAILY_TOTAL_METRICS = frozenset({"steps", "sleep_duration"})  # one stored row per day/night


@dataclass(frozen=True)
class MeasurementRow:
    metric_type: str
    value: float
    source_platform: str
    measured_at: datetime
    ingested_at: datetime | None


@dataclass(frozen=True)
class DailyValue:
    day: date
    value: float
    sample_count: int


def _as_utc(dt: datetime) -> datetime:
    # SQLite (tests) returns naive datetimes; stored values are always UTC.
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def local_day(dt: datetime, tz: ZoneInfo) -> date:
    return _as_utc(dt).astimezone(tz).date()


def build_daily_series(
    rows: list[MeasurementRow], metric_type: str, tz: ZoneInfo
) -> dict[str, dict[date, DailyValue]]:
    """Returns {source_platform: {local_day: DailyValue}} for one metric."""
    if metric_type not in POINT_METRICS | DAILY_TOTAL_METRICS:
        raise ValueError(f"metric not supported by baseline-v1: {metric_type}")

    grouped: dict[tuple[str, date], list[MeasurementRow]] = defaultdict(list)
    for row in rows:
        if row.metric_type != metric_type:
            continue
        grouped[(row.source_platform, local_day(row.measured_at, tz))].append(row)

    series: dict[str, dict[date, DailyValue]] = defaultdict(dict)
    for (source, day), day_rows in grouped.items():
        if metric_type in POINT_METRICS:
            value = statistics.median(r.value for r in day_rows)
        else:
            # Normally exactly one row; after a timezone change two daily
            # totals can land on the same local day — the freshest wins.
            freshest = max(
                day_rows,
                key=lambda r: (
                    _as_utc(r.ingested_at) if r.ingested_at else datetime.min.replace(tzinfo=timezone.utc),
                    _as_utc(r.measured_at),
                ),
            )
            value = freshest.value
        series[source][day] = DailyValue(day=day, value=value, sample_count=len(day_rows))
    return dict(series)


def choose_source(series_by_source: dict[str, dict[date, DailyValue]], start: date, end: date) -> str | None:
    """The source with the most days of data in [start, end]; ties → alphabetical."""
    counts = {
        source: sum(1 for d in days if start <= d <= end)
        for source, days in series_by_source.items()
    }
    counts = {s: c for s, c in counts.items() if c > 0}
    if not counts:
        return None
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
