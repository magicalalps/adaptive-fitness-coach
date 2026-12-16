# Data Dictionary — Adaptive AI Fitness Coach

Status: Draft (Milestone 0), updated for Milestone 2 implementation
Last updated: 2026-11-13

**Milestone 2 addendum** (implementation, not just design):
- Only 8 metric types are actually ingestible via `POST /sync/measurements`
  today: `steps`, `distance`, `active_minutes`, `resting_heart_rate`,
  `heart_rate`, `hrv`, `vo2_max`, `sleep_duration`. Running-specific
  attributes (pace, speed, elevation gain, heart-rate zone minutes) live as
  fields on `workouts` rows instead of the scalar stream — see
  `DATABASE_DESIGN.md` Milestone 2 addendum.
- **Update vs. dedup-skip on resync**: `steps`, `distance`,
  `active_minutes`, and `sleep_duration` are *daily aggregates* that the
  source recomputes as more of the day's data arrives (e.g. a step count
  recalculated after a late-syncing sample). Re-syncing the same
  `(metric_type, original_source_id)` key for these **updates** the stored
  value. Point-sample metrics (`heart_rate`, `resting_heart_rate`, `hrv`,
  `vo2_max`) are immutable once recorded, so a resync under the same key is
  always a no-op (`status: duplicate`). See
  `backend/app/schemas/ingestion.py::AGGREGATE_METRIC_TYPES`.
- `elevation_gain_meters` on `workouts` will be null for Apple HealthKit —
  true elevation gain needs workout *route* data (`HKWorkoutRoute`), which
  the current mobile integration does not read.
- Sleep is stored as one `sleep_duration` measurement per night (summed
  from HealthKit's stage-interval samples). A "night" is the local
  noon-to-noon window, keyed by the evening's date
  (`sleep_duration:YYYY-MM-DD`, `measured_at` = local noon starting the
  window); overlapping asleep intervals from multiple sources are unioned,
  not summed —
  not a stage-level breakdown. A dedicated `sleep_sessions` table with
  stage detail is deferred to Milestone 3.
- HRV: requested from HealthKit directly in milliseconds, the canonical
  unit below.
- Daily aggregates (steps/distance/active_minutes) are bucketed by the
  device's **local** calendar day (HealthKit statistics query, calendar
  `{ day: 1 }` interval anchored at local midnight, so DST days are
  23h/25h). Key `<metric>:YYYY-MM-DD`, `measured_at` = local midnight as
  a UTC instant. Incremental syncs widen their start back to local
  midnight so a partial day never overwrites a full one.
- The app builds and launches on the iOS simulator, but the HealthKit
  read code has not yet been exercised end-to-end against real or
  simulator Health data. See `docs/PROJECT_STATUS.md`.

## 1. Normalized measurement record

Every ingested measurement, regardless of source, is normalized to this
shape before storage in `health_measurements`:

| Field | Notes |
|---|---|
| user_id | owner, required |
| metric_type | enum, see §3 |
| value | canonical-unit numeric value |
| unit | canonical unit for that metric_type (see §3) |
| source_platform | `apple_healthkit`, `android_health_connect`, (future: `garmin`, `whoop`, `oura`, `fitbit`, `strava`) |
| source_device | e.g. "Apple Watch Series 9", nullable if unknown |
| measured_at | UTC timestamp of the actual measurement |
| ingested_at | UTC timestamp the backend received/stored it |
| original_source_id | source platform's own record identifier — the dedup key component |
| measurement_type | `measured` \| `estimated` \| `derived` |
| metadata | JSON, source-specific extras that don't warrant a column |

**Measurement type matters**: VO2 max and many "recovery scores" are
*estimated* by the source platform's own algorithm, not directly
measured. HRV-derived readiness is *derived*. The product must not
present an estimate with the same confidence language as a direct
measurement.

## 2. Deduplication

Dedup key: `(user_id, metric_type, source_platform, original_source_id)`.
If the same workout is visible through two connected sources (e.g.
phone + watch both reporting to HealthKit), HealthKit/Health Connect
itself is the source of truth the app reads from — the backend trusts
the OS-level aggregation and does not attempt cross-brand reconciliation
in the MVP (see `PRODUCT_REQUIREMENTS.md` out-of-scope: only two sources
at MVP, so this is tractable).

## 3. Metric catalog (MVP)

### Activity
| metric_type | canonical unit |
|---|---|
| steps | count |
| distance | meters |
| active_minutes | minutes |
| workout_frequency | count / week (derived, not stored raw) |
| workout_duration | seconds |
| workout_type | enum (run, strength, walk, cycle, other) |

### Cardiovascular
| metric_type | canonical unit |
|---|---|
| resting_heart_rate | bpm |
| heart_rate | bpm (time-series) |
| hrv | ms |
| vo2_max | ml/kg/min (measurement_type = estimated) |

### Sleep
| metric_type | canonical unit |
|---|---|
| sleep_duration | minutes |
| sleep_start / sleep_end | UTC timestamp |
| sleep_stage_breakdown | minutes per stage (measurement_type = estimated, where available) |

### Running
| metric_type | canonical unit |
|---|---|
| distance | meters |
| pace | seconds/km (derived from distance+duration, not double-stored as raw) |
| speed | m/s |
| elevation_gain | meters |
| heart_rate_zone_minutes | minutes per zone, where available |

### Recovery
| metric_type | canonical unit |
|---|---|
| hrv_trend | derived, from `personal_baselines` |
| resting_heart_rate_trend | derived |
| sleep_trend | derived |
| source_recovery_score | passthrough, measurement_type = estimated, source-specific — never presented as the product's own assessment |

## 4. Unit normalization rules

- Distance: always stored in meters; display units (km/mi) are a
  presentation concern in the mobile app, driven by `user_profiles`
  preference.
- Duration: seconds or minutes consistently per field (see table above),
  never mixed within one metric_type.
- Heart rate: bpm, integer.
- All timestamps stored UTC; user's local timezone is a profile/display
  concern, applied at render time and when defining "day" boundaries for
  daily summaries (important — a day boundary computed in UTC vs. local
  time changes which workout counts toward which day).

## 5. Confidence & coverage

`personal_baselines` and `fitness_analytics` results always carry a data
coverage percentage and a confidence indicator. A metric with coverage
below the methodology's minimum threshold must not be presented as a
confident personal baseline — show "insufficient data" instead of a
number dressed up as reliable (see `PRODUCT_REQUIREMENTS.md` §6).
