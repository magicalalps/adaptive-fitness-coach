"""Workout frequency and weekly volume — methodology `workout-v1`.

Pure functions — no DB access. Every constant here is documented in
docs/ANALYTICS_METHODOLOGY.md; changing one requires bumping
METHODOLOGY_VERSION.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.analytics.baselines import BaselineStats, compute_stats
from app.analytics.daily_series import local_day
from app.analytics.trends import classify
from app.analytics.workout_dedup import dedupe_overlapping

METHODOLOGY_VERSION = "workout-v2"  # v2: overlapping duplicate sessions counted once
WEEKS_RETURNED = 8
BASELINE_WEEKS = 4
MIN_COVERED_BASELINE_WEEKS = 3
MIN_TRACKED_DAYS_PER_WEEK = 4  # days with heart-rate readings → watch was worn

MEASURES: dict[str, str] = {
    "workouts_per_week": "count",
    "minutes_per_week": "minute",
}


@dataclass(frozen=True)
class WorkoutRow:
    id: str
    source_platform: str
    workout_type: str
    start_at: datetime
    duration_seconds: float
    distance_meters: float | None
    average_heart_rate_bpm: float | None = None


@dataclass
class TypeTotals:
    count: int = 0
    duration_minutes: float = 0.0
    distance_meters: float = 0.0


@dataclass
class WeekSummary:
    week_start: date
    week_end: date
    tracked_days: int
    covered: bool
    workout_count: int
    total_duration_minutes: float
    total_distance_meters: float
    by_type: dict[str, TypeTotals]
    workout_ids: list[str]  # provenance
    duplicates_excluded: dict[str, str] = field(default_factory=dict)  # excluded id -> kept id

    def measure(self, name: str) -> float:
        return float(self.workout_count) if name == "workouts_per_week" else self.total_duration_minutes


@dataclass
class MeasureResult:
    measure: str
    unit: str
    # baseline: last 4 weeks
    baseline_status: str  # "established" | "insufficient_data"
    confidence: str | None  # "high" (4 covered weeks) | "moderate" (3) | None
    baseline_covered_weeks: int
    baseline_stats: BaselineStats | None
    # trend: last week vs the 4 weeks before
    trend_status: str  # "ok" | "insufficient_data"
    trend_insufficient_reason: str | None  # "recent" | "reference" | "both" | None
    recent_value: float | None
    reference_covered_weeks: int
    reference_stats: BaselineStats | None
    direction: str | None
    change: float | None
    change_pct: float | None


@dataclass
class WorkoutAnalytics:
    source_platform: str | None
    weeks: list[WeekSummary]  # oldest → newest; last one is "last week"
    measures: list[MeasureResult] = field(default_factory=list)
    methodology_version: str = METHODOLOGY_VERSION
    min_tracked_days_per_week: int = MIN_TRACKED_DAYS_PER_WEEK
    min_covered_weeks: int = MIN_COVERED_BASELINE_WEEKS


def week_ranges(as_of: date, n: int = WEEKS_RETURNED) -> list[tuple[date, date]]:
    """n complete 7-day blocks, the newest ending yesterday; oldest first."""
    end = as_of - timedelta(days=1)
    ranges = []
    for i in range(n):
        week_end = end - timedelta(days=7 * i)
        ranges.append((week_end - timedelta(days=6), week_end))
    return list(reversed(ranges))


def choose_workout_source(workouts: list[WorkoutRow], start: date, end: date, tz: ZoneInfo) -> str | None:
    counts: dict[str, int] = defaultdict(int)
    for w in workouts:
        if start <= local_day(w.start_at, tz) <= end:
            counts[w.source_platform] += 1
    if not counts:
        return None
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def summarize_weeks(
    workouts: list[WorkoutRow],
    tracked_days: set[date],
    as_of: date,
    tz: ZoneInfo,
    source: str | None,
    duplicates: dict[str, str] | None = None,
) -> list[WeekSummary]:
    """`workouts` must already be de-duplicated; `duplicates` ({excluded: kept})
    is reported per week for provenance."""
    duplicates = duplicates or {}
    kept_week: dict[str, date] = {w.id: local_day(w.start_at, tz) for w in workouts}
    weeks = []
    for start, end in week_ranges(as_of):
        in_week = sorted(
            (
                w
                for w in workouts
                if w.source_platform == source and start <= local_day(w.start_at, tz) <= end
            ),
            key=lambda w: w.start_at,
        )
        by_type: dict[str, TypeTotals] = {}
        for w in in_week:
            t = by_type.setdefault(w.workout_type, TypeTotals())
            t.count += 1
            t.duration_minutes += w.duration_seconds / 60
            t.distance_meters += w.distance_meters or 0.0
        for t in by_type.values():
            t.duration_minutes = round(t.duration_minutes, 1)
            t.distance_meters = round(t.distance_meters, 1)

        n_tracked = sum(1 for d in tracked_days if start <= d <= end)
        weeks.append(
            WeekSummary(
                week_start=start,
                week_end=end,
                tracked_days=n_tracked,
                covered=n_tracked >= MIN_TRACKED_DAYS_PER_WEEK,
                workout_count=len(in_week),
                total_duration_minutes=round(sum(w.duration_seconds for w in in_week) / 60, 1),
                total_distance_meters=round(sum(w.distance_meters or 0.0 for w in in_week), 1),
                by_type=by_type,
                workout_ids=[w.id for w in in_week],
                duplicates_excluded={
                    dup: kept for dup, kept in duplicates.items() if start <= kept_week.get(kept, date.min) <= end
                },
            )
        )
    return weeks


def _measure_result(name: str, weeks: list[WeekSummary]) -> MeasureResult:
    last4 = weeks[-BASELINE_WEEKS:]
    recent = weeks[-1]
    reference = weeks[-1 - BASELINE_WEEKS : -1]

    baseline_vals = [w.measure(name) for w in last4 if w.covered]
    n_base = len(baseline_vals)
    if n_base >= BASELINE_WEEKS:
        b_status, conf = "established", "high"
    elif n_base >= MIN_COVERED_BASELINE_WEEKS:
        b_status, conf = "established", "moderate"
    else:
        b_status, conf = "insufficient_data", None
    b_stats = compute_stats(baseline_vals) if b_status == "established" else None

    ref_vals = [w.measure(name) for w in reference if w.covered]
    recent_ok = recent.covered
    ref_ok = len(ref_vals) >= MIN_COVERED_BASELINE_WEEKS
    reason = {(True, True): None, (False, True): "recent", (True, False): "reference", (False, False): "both"}[
        (recent_ok, ref_ok)
    ]
    recent_value = round(recent.measure(name), 1) if recent_ok else None
    ref_stats = compute_stats(ref_vals) if ref_ok else None

    direction = change = change_pct = None
    if recent_value is not None and ref_stats is not None:
        direction = classify(recent_value, ref_stats)
        change = round(recent_value - ref_stats.median, 1)
        change_pct = round(change / ref_stats.median * 100, 1) if ref_stats.median else None

    return MeasureResult(
        measure=name,
        unit=MEASURES[name],
        baseline_status=b_status,
        confidence=conf,
        baseline_covered_weeks=n_base,
        baseline_stats=b_stats,
        trend_status="ok" if reason is None else "insufficient_data",
        trend_insufficient_reason=reason,
        recent_value=recent_value,
        reference_covered_weeks=len(ref_vals),
        reference_stats=ref_stats,
        direction=direction,
        change=change,
        change_pct=change_pct,
    )


def compute_workout_analytics(
    workouts: list[WorkoutRow],
    heart_rate_days_by_source: dict[str, set[date]],
    as_of: date,
    tz: ZoneInfo,
) -> WorkoutAnalytics:
    """heart_rate_days_by_source: local days with ≥1 heart-rate reading, per source —
    the evidence that the wearable was worn (so a week with no workouts is a real 0)."""
    ranges = week_ranges(as_of)
    span_start, span_end = ranges[0][0], ranges[-1][1]
    source = choose_workout_source(workouts, span_start, span_end, tz)
    if source is None:
        # No workouts at all: coverage still comes from the source with the most worn days.
        candidates = {
            s: sum(1 for d in days if span_start <= d <= span_end)
            for s, days in heart_rate_days_by_source.items()
        }
        candidates = {s: c for s, c in candidates.items() if c > 0}
        source = sorted(candidates.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if candidates else None

    tracked = heart_rate_days_by_source.get(source, set()) if source else set()
    kept, duplicates = dedupe_overlapping([w for w in workouts if w.source_platform == source])
    weeks = summarize_weeks(kept, tracked, as_of, tz, source, duplicates)
    return WorkoutAnalytics(
        source_platform=source,
        weeks=weeks,
        measures=[_measure_result(name, weeks) for name in MEASURES],
    )
