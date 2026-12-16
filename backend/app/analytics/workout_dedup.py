"""Detect the same workout session recorded more than once (e.g. by two apps
writing to Apple Health). Pure functions — no DB access.

Stored rows are never modified: duplicates are only excluded from
calculations, and reported, so provenance stays intact. Rules documented
in docs/ANALYTICS_METHODOLOGY.md ("Overlapping duplicate workouts").
"""

from datetime import datetime, timezone
from typing import Protocol

MIN_OVERLAP_FRACTION = 0.5  # of the shorter workout's duration


class WorkoutLike(Protocol):
    id: str
    source_platform: str
    workout_type: str
    start_at: datetime
    duration_seconds: float
    distance_meters: float | None


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _interval(w: WorkoutLike) -> tuple[float, float]:
    start = _utc(w.start_at).timestamp()
    return start, start + w.duration_seconds


def are_duplicates(a: WorkoutLike, b: WorkoutLike) -> bool:
    if a.workout_type != b.workout_type or a.source_platform != b.source_platform:
        return False
    (a0, a1), (b0, b1) = _interval(a), _interval(b)
    overlap = min(a1, b1) - max(a0, b0)
    shorter = min(a.duration_seconds, b.duration_seconds)
    return shorter > 0 and overlap >= MIN_OVERLAP_FRACTION * shorter


def _keep_key(w: WorkoutLike):
    """Best record in a duplicate group sorts first.
    With distance: highest average speed (extra recorded time with no extra
    movement means a session left running). Without distance: longest.
    Ties: earlier start, then id — so the result never depends on input order."""
    has_distance = bool(w.distance_meters) and w.duration_seconds > 0
    speed = (w.distance_meters / w.duration_seconds) if has_distance else 0.0
    return (
        0 if has_distance else 1,
        -speed,
        -w.duration_seconds,
        _utc(w.start_at),
        w.id,
    )


def dedupe_overlapping(workouts: list) -> tuple[list, dict[str, str]]:
    """Returns (kept workouts, {excluded_id: kept_id})."""
    items = sorted(workouts, key=lambda w: (_utc(w.start_at), w.id))
    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if are_duplicates(items[i], items[j]):
                parent[find(j)] = find(i)

    groups: dict[int, list] = {}
    for i, w in enumerate(items):
        groups.setdefault(find(i), []).append(w)

    kept, excluded = [], {}
    for group in groups.values():
        best = min(group, key=_keep_key)
        kept.append(best)
        for w in group:
            if w is not best:
                excluded[w.id] = best.id
    kept.sort(key=lambda w: (_utc(w.start_at), w.id))
    return kept, excluded
