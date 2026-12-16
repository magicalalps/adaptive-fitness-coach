from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.analytics import service as analytics_service
from app.analytics.baselines import METHODOLOGY_VERSION, BaselineResult, baseline_window
from app.analytics.trends import METHODOLOGY_VERSION as TREND_METHODOLOGY_VERSION
from app.analytics.trends import TrendResult, trend_windows
from app.analytics import running as running_analytics
from app.analytics.workouts import METHODOLOGY_VERSION as WORKOUT_METHODOLOGY_VERSION
from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.analytics import (
    BaselineRead,
    BaselineStatsRead,
    BaselinesResponse,
    DailyValueRead,
    RunningAnalyticsResponse,
    RunRead,
    TrendRead,
    TrendsResponse,
    WeekSummaryRead,
    WorkoutAnalyticsResponse,
    WorkoutMeasureRead,
    WorkoutTypeTotalsRead,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _to_read(b: BaselineResult) -> BaselineRead:
    return BaselineRead(
        metric_type=b.metric_type,
        unit=b.unit,
        status=b.status,
        confidence=b.confidence,
        days_with_data=b.days_with_data,
        min_days_required=b.min_days_required,
        window_days=b.window_days,
        coverage_pct=b.coverage_pct,
        source_platform=b.source_platform,
        stats=BaselineStatsRead(**vars(b.stats)) if b.stats else None,
        daily_values=_daily(b.daily_values),
    )


def _daily(values) -> list[DailyValueRead]:
    return [DailyValueRead(date=d.day, value=d.value, sample_count=d.sample_count) for d in values]


def _resolve_as_of(current_user: User, as_of: date | None):
    tz = analytics_service.resolve_timezone(current_user.profile.timezone)
    today = analytics_service.today_in(tz)
    as_of = as_of or today
    if as_of > today:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="as_of cannot be in the future")
    return tz, as_of


@router.get("/baselines", response_model=BaselinesResponse)
def get_baselines(
    as_of: date | None = Query(
        None, description="Compute as of this local date (window ends the day before). Default: today."
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BaselinesResponse:
    tz, as_of = _resolve_as_of(current_user, as_of)
    results = analytics_service.compute_all_baselines(db, current_user.id, tz, as_of)
    start, end = baseline_window(as_of)
    return BaselinesResponse(
        methodology_version=METHODOLOGY_VERSION,
        as_of=as_of,
        timezone=tz.key,
        window_start=start,
        window_end=end,
        baselines=[_to_read(b) for b in results],
    )


def _trend_to_read(t: TrendResult) -> TrendRead:
    return TrendRead(
        metric_type=t.metric_type,
        unit=t.unit,
        status=t.status,
        insufficient_reason=t.insufficient_reason,
        direction=t.direction,
        source_platform=t.source_platform,
        recent_median=t.recent_median,
        recent_days_with_data=t.recent_days_with_data,
        min_recent_days=t.min_recent_days,
        reference_days_with_data=t.reference_days_with_data,
        min_reference_days=t.min_reference_days,
        reference_stats=BaselineStatsRead(**vars(t.reference_stats)) if t.reference_stats else None,
        change=t.change,
        change_pct=t.change_pct,
        daily_values=_daily(t.daily_values),
    )


@router.get("/trends", response_model=TrendsResponse)
def get_trends(
    as_of: date | None = Query(
        None, description="Compute as of this local date (recent window ends the day before). Default: today."
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrendsResponse:
    tz, as_of = _resolve_as_of(current_user, as_of)
    results = analytics_service.compute_all_trends(db, current_user.id, tz, as_of)
    w = trend_windows(as_of)
    return TrendsResponse(
        methodology_version=TREND_METHODOLOGY_VERSION,
        as_of=as_of,
        timezone=tz.key,
        recent_start=w.recent_start,
        recent_end=w.recent_end,
        reference_start=w.reference_start,
        reference_end=w.reference_end,
        trends=[_trend_to_read(t) for t in results],
    )


@router.get("/workouts", response_model=WorkoutAnalyticsResponse)
def get_workout_analytics(
    as_of: date | None = Query(
        None, description="Compute as of this local date (last week ends the day before). Default: today."
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkoutAnalyticsResponse:
    tz, as_of = _resolve_as_of(current_user, as_of)
    result = analytics_service.compute_workouts(db, current_user.id, tz, as_of)

    def stats(s):
        return BaselineStatsRead(**vars(s)) if s else None

    return WorkoutAnalyticsResponse(
        methodology_version=WORKOUT_METHODOLOGY_VERSION,
        as_of=as_of,
        timezone=tz.key,
        source_platform=result.source_platform,
        min_tracked_days_per_week=result.min_tracked_days_per_week,
        min_covered_weeks=result.min_covered_weeks,
        weeks=[
            WeekSummaryRead(
                week_start=w.week_start,
                week_end=w.week_end,
                tracked_days=w.tracked_days,
                covered=w.covered,
                workout_count=w.workout_count,
                total_duration_minutes=w.total_duration_minutes,
                total_distance_meters=w.total_distance_meters,
                by_type={k: WorkoutTypeTotalsRead(**vars(v)) for k, v in w.by_type.items()},
                workout_ids=w.workout_ids,
                duplicates_excluded=w.duplicates_excluded,
            )
            for w in result.weeks
        ],
        measures=[
            WorkoutMeasureRead(
                measure=m.measure,
                unit=m.unit,
                baseline_status=m.baseline_status,
                confidence=m.confidence,
                baseline_covered_weeks=m.baseline_covered_weeks,
                baseline_stats=stats(m.baseline_stats),
                trend_status=m.trend_status,
                trend_insufficient_reason=m.trend_insufficient_reason,
                recent_value=m.recent_value,
                reference_covered_weeks=m.reference_covered_weeks,
                reference_stats=stats(m.reference_stats),
                direction=m.direction,
                change=m.change,
                change_pct=m.change_pct,
            )
            for m in result.measures
        ],
    )


@router.get("/running", response_model=RunningAnalyticsResponse)
def get_running_analytics(
    as_of: date | None = Query(None, description="Compute as of this local date. Default: today."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RunningAnalyticsResponse:
    tz, as_of = _resolve_as_of(current_user, as_of)
    r = analytics_service.compute_running_analytics(db, current_user.id, tz, as_of)
    w = r.windows

    def stats(s):
        return BaselineStatsRead(**vars(s)) if s else None

    return RunningAnalyticsResponse(
        methodology_version=r.methodology_version,
        as_of=as_of,
        timezone=tz.key,
        source_platform=r.source_platform,
        list_start=w.list_start,
        baseline_start=w.baseline_start,
        recent_start=w.recent_start,
        reference_start=w.reference_start,
        reference_end=w.reference_end,
        end=w.end,
        min_runs_for_baseline=running_analytics.MIN_RUNS_FOR_BASELINE,
        min_recent_runs=running_analytics.MIN_RECENT_RUNS,
        min_reference_runs=running_analytics.MIN_REFERENCE_RUNS,
        baseline_status=r.baseline_status,
        confidence=r.confidence,
        baseline_runs=r.baseline_runs,
        baseline_stats=stats(r.baseline_stats),
        baseline_median_distance_m=r.baseline_median_distance_m,
        trend_status=r.trend_status,
        trend_insufficient_reason=r.trend_insufficient_reason,
        recent_runs=r.recent_runs,
        recent_median_pace=r.recent_median_pace,
        reference_runs=r.reference_runs,
        reference_stats=stats(r.reference_stats),
        direction=r.direction,
        change_s_per_km=r.change_s_per_km,
        change_pct=r.change_pct,
        runs=[
            RunRead(
                id=e.id,
                date=e.day,
                distance_meters=e.distance_meters,
                duration_seconds=e.duration_seconds,
                pace_s_per_km=e.pace_s_per_km,
                average_heart_rate_bpm=e.average_heart_rate_bpm,
                included=e.included,
                excluded_reason=e.excluded_reason,
                duplicate_of=e.duplicate_of,
            )
            for e in r.runs
        ],
    )
