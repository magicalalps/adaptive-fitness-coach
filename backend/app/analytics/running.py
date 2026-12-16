"""Running pace — methodology `running-v1`.

Pure functions — no DB access. Every constant here is documented in
docs/ANALYTICS_METHODOLOGY.md; changing one requires bumping
METHODOLOGY_VERSION.
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from app.analytics.baselines import BaselineStats, compute_stats
from app.analytics.daily_series import local_day
from app.analytics.workout_dedup import dedupe_overlapping
from app.analytics.workouts import WorkoutRow

METHODOLOGY_VERSION = "running-v1"
RUN_TYPE = "run"
MIN_RUN_DISTANCE_M = 1000.0
MIN_PLAUSIBLE_PACE_S_PER_KM = 150.0  # 2:30 /km
MAX_PLAUSIBLE_PACE_S_PER_KM = 900.0  # 15:00 /km

LIST_DAYS = 56  # runs listed for display/provenance
BASELINE_DAYS = 28
MIN_RUNS_FOR_BASELINE = 3
MIN_RUNS_FOR_HIGH_CONFIDENCE = 6
RECENT_DAYS = 14
MIN_RECENT_RUNS = 2
REFERENCE_DAYS = 28
MIN_REFERENCE_RUNS = 3


@dataclass(frozen=True)
class RunWindows:
    list_start: date
    baseline_start: date
    recent_start: date
    reference_start: date
    reference_end: date
    end: date  # yesterday


@dataclass
class RunEntry:
    id: str
    day: date
    distance_meters: float | None
    duration_seconds: float
    pace_s_per_km: float | None
    average_heart_rate_bpm: float | None
    included: bool
    excluded_reason: str | None  # "duplicate" | "no_distance" | "too_short" | "implausible_pace"
    duplicate_of: str | None


@dataclass
class RunningAnalytics:
    source_platform: str | None
    windows: RunWindows
    runs: list[RunEntry]  # newest first
    baseline_status: str  # "established" | "insufficient_data"
    confidence: str | None
    baseline_runs: int
    baseline_stats: BaselineStats | None  # pace, s/km — lower is faster
    baseline_median_distance_m: float | None
    trend_status: str  # "ok" | "insufficient_data"
    trend_insufficient_reason: str | None
    recent_runs: int
    recent_median_pace: float | None
    reference_runs: int
    reference_stats: BaselineStats | None
    direction: str | None  # "faster" | "slower" | "in_line"
    change_s_per_km: float | None  # recent - reference median; negative = faster
    change_pct: float | None
    methodology_version: str = METHODOLOGY_VERSION


def run_windows(as_of: date) -> RunWindows:
    end = as_of - timedelta(days=1)
    recent_start = end - timedelta(days=RECENT_DAYS - 1)
    reference_end = recent_start - timedelta(days=1)
    return RunWindows(
        list_start=end - timedelta(days=LIST_DAYS - 1),
        baseline_start=end - timedelta(days=BASELINE_DAYS - 1),
        recent_start=recent_start,
        reference_start=reference_end - timedelta(days=REFERENCE_DAYS - 1),
        reference_end=reference_end,
        end=end,
    )


def pace_s_per_km(distance_m: float | None, duration_s: float) -> float | None:
    if not distance_m or distance_m <= 0 or duration_s <= 0:
        return None
    return duration_s / (distance_m / 1000.0)


def classify_pace(recent: float, ref: BaselineStats) -> str:
    """Lower pace = faster. Boundaries inclusive = in line."""
    if recent < ref.p25:
        return "faster"
    if recent > ref.p75:
        return "slower"
    return "in_line"


def _entry(w: WorkoutRow, day: date, duplicate_of: str | None) -> RunEntry:
    pace = pace_s_per_km(w.distance_meters, w.duration_seconds)
    if duplicate_of:
        reason = "duplicate"
    elif pace is None:
        reason = "no_distance"
    elif w.distance_meters < MIN_RUN_DISTANCE_M:
        reason = "too_short"
    elif not (MIN_PLAUSIBLE_PACE_S_PER_KM <= pace <= MAX_PLAUSIBLE_PACE_S_PER_KM):
        reason = "implausible_pace"
    else:
        reason = None
    return RunEntry(
        id=w.id,
        day=day,
        distance_meters=w.distance_meters,
        duration_seconds=w.duration_seconds,
        pace_s_per_km=round(pace, 1) if pace is not None else None,
        average_heart_rate_bpm=w.average_heart_rate_bpm,
        included=reason is None,
        excluded_reason=reason,
        duplicate_of=duplicate_of,
    )


def compute_running(workouts: list[WorkoutRow], as_of: date, tz: ZoneInfo) -> RunningAnalytics:
    w = run_windows(as_of)
    runs = [
        x for x in workouts if x.workout_type == RUN_TYPE and w.list_start <= local_day(x.start_at, tz) <= w.end
    ]

    counts: dict[str, int] = defaultdict(int)
    for r in runs:
        counts[r.source_platform] += 1
    source = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if counts else None
    runs = [r for r in runs if r.source_platform == source]

    _, duplicates = dedupe_overlapping(runs)
    entries = sorted(
        (_entry(r, local_day(r.start_at, tz), duplicates.get(r.id)) for r in runs),
        key=lambda e: (e.day, e.id),
        reverse=True,
    )

    def paces(start: date, end: date) -> list[float]:
        return [e.pace_s_per_km for e in entries if e.included and start <= e.day <= end]

    def distances(start: date, end: date) -> list[float]:
        return [e.distance_meters for e in entries if e.included and start <= e.day <= end]

    base = paces(w.baseline_start, w.end)
    if len(base) >= MIN_RUNS_FOR_HIGH_CONFIDENCE:
        b_status, conf = "established", "high"
    elif len(base) >= MIN_RUNS_FOR_BASELINE:
        b_status, conf = "established", "moderate"
    else:
        b_status, conf = "insufficient_data", None
    b_stats = compute_stats(base) if b_status == "established" else None
    base_dist = distances(w.baseline_start, w.end)

    recent = paces(w.recent_start, w.end)
    reference = paces(w.reference_start, w.reference_end)
    recent_ok, ref_ok = len(recent) >= MIN_RECENT_RUNS, len(reference) >= MIN_REFERENCE_RUNS
    reason = {(True, True): None, (False, True): "recent", (True, False): "reference", (False, False): "both"}[
        (recent_ok, ref_ok)
    ]
    recent_median = round(statistics.median(recent), 1) if recent_ok else None
    ref_stats = compute_stats(reference) if ref_ok else None

    direction = change = change_pct = None
    if recent_median is not None and ref_stats is not None:
        direction = classify_pace(recent_median, ref_stats)
        change = round(recent_median - ref_stats.median, 1)
        change_pct = round(change / ref_stats.median * 100, 1)

    return RunningAnalytics(
        source_platform=source,
        windows=w,
        runs=entries,
        baseline_status=b_status,
        confidence=conf,
        baseline_runs=len(base),
        baseline_stats=b_stats,
        baseline_median_distance_m=round(statistics.median(base_dist), 1) if base_dist else None,
        trend_status="ok" if reason is None else "insufficient_data",
        trend_insufficient_reason=reason,
        recent_runs=len(recent),
        recent_median_pace=recent_median,
        reference_runs=len(reference),
        reference_stats=ref_stats,
        direction=direction,
        change_s_per_km=change,
        change_pct=change_pct,
    )
