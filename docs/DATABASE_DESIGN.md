# Database Design — Adaptive AI Fitness Coach

Status: Draft (Milestone 0)
Last updated: 2026-11-12

PostgreSQL, UUID primary keys, UTC timestamps everywhere, foreign keys
enforced at the database level. This document describes entity
responsibilities and relationships; exact column types/constraints are
finalized in Alembic migrations during Milestone 1+.

**Milestone 1 addendum**: a `refresh_tokens` table (id, user_id,
token_hash, expires_at, revoked_at, created_at) was added — not present
in the original §1 diagram below. It stores only a hash of each issued
refresh token so logout/rotation can revoke server-side without storing
raw tokens. `users`, `user_profiles`, and `fitness_goals` are implemented
and migrated as designed below.

**Milestone 2 addendum**: `wearable_connections`, `sync_jobs`,
`health_measurements`, and `workouts` are now implemented and migrated,
with two deviations from the original design:
- **No `data_sources` reference table.** `platform`/`source_platform` are
  plain validated strings (Pydantic enum at the schema layer —
  `apple_healthkit`, `android_health_connect`) rather than a foreign key
  to a lookup table. Two platforms isn't enough to justify the join; add
  the table back if/when a third source needs capability metadata that
  can't live in code.
- **`workouts` has no `sleep_sessions` counterpart yet.** Sleep is
  ingested as scalar `sleep_duration` rows on the generic measurement
  stream (one per night), not a dedicated table with stage breakdown —
  deferred to Milestone 3 when sleep analytics are actually built. See
  `DATA_DICTIONARY.md` Milestone 2 addendum.

All other entities (`personal_baselines`, `fitness_analytics`,
`recommendations`, `recommendation_evaluations`, `coach_conversations`,
`coach_messages`, `user_consents`, `audit_logs`) remain planned for later
milestones.

## 1. Entity-relationship overview

```mermaid
erDiagram
    users ||--o| user_profiles : has
    users ||--o{ fitness_goals : sets
    users ||--o{ wearable_connections : authorizes
    users ||--o{ health_measurements : owns
    users ||--o{ workouts : owns
    users ||--o{ sleep_sessions : owns
    users ||--o{ daily_activity_summaries : owns
    users ||--o{ personal_baselines : owns
    users ||--o{ fitness_analytics : owns
    users ||--o{ recommendations : receives
    users ||--o{ coach_conversations : starts
    users ||--o{ user_consents : grants
    users ||--o{ audit_logs : generates

    data_sources ||--o{ wearable_connections : "backs"
    wearable_connections ||--o{ sync_jobs : runs
    sync_jobs ||--o{ health_measurements : produces

    recommendations ||--o| recommendation_evaluations : evaluated_by
    coach_conversations ||--o{ coach_messages : contains
```

## 2. Entity responsibilities

**users** — identity, credentials (hashed), status. No health data lives
here.

**user_profiles** — display name, demographics relevant to baselines
(e.g. age band, sex-at-birth if volunteered for physiological norms),
units preference, timezone.

**fitness_goals** — one or more goals per user (e.g. "improve 5K time",
"increase strength training consistency"), goal type, target, target
date, status (active/completed/abandoned). Analytics and recommendations
are evaluated against the *active* goal(s).

**wearable_connections** — a user's authorization to a given
`data_sources` entry (e.g. Apple Health, Health Connect), connection
status, scopes granted, last successful sync time.

**data_sources** — static-ish reference table of supported platforms
(apple_healthkit, android_health_connect, ... future: garmin, whoop,
oura, fitbit, strava) and their capabilities.

**sync_jobs** — one row per sync attempt (incremental or backfill):
status, time range covered, records ingested, records deduplicated,
error detail. This is the audit trail for "why is my data missing/stale."

**health_measurements** — the normalized measurement fact table. Every
row carries full provenance (see `DATA_DICTIONARY.md` for the exact
field list: metric type, value, unit, source platform/device, measured
vs. ingested timestamp, original source identifier, measurement type —
measured/estimated/derived). Deduplication key: (user_id, metric_type,
source platform, original_source_identifier).

**workouts** — discrete exercise sessions (type, start/end, duration,
distance, pace, elevation, heart-rate zone breakdown where available).
Distinct from the generic measurement stream because workouts have
session-level structure analytics depend on.

**sleep_sessions** — one row per sleep period: timing, duration, stage
breakdown where available, source.

**daily_activity_summaries** — per-user-per-day rollups (steps, active
minutes, distance) materialized from `health_measurements` /
`workouts` for fast dashboard reads.

**personal_baselines** — computed baseline per user per metric per
methodology version: rolling average/median, standard deviation, trend
direction, data coverage %, confidence level, computation window, the
methodology version used (reproducibility — see
`SYSTEM_ARCHITECTURE.md` §2 determinism requirement).

**fitness_analytics** — computed analytics results (sleep trend,
cardiovascular trend, training load, running performance, etc.) with
supporting measurement references, so every number shown in the app is
traceable back to source rows.

**recommendations** — see the full field list in
`IMPLEMENTATION_PLAN.md` / Milestone 4-5 design: category, action,
rationale, supporting measurements, baseline comparison, confidence,
data coverage, known limitations, creation date, expected observation
period, evaluation date, user feedback, evaluation status.

**recommendation_evaluations** — the outcome-evaluation record produced
after the observation period: what was observed, whether the expected
direction occurred, confidence, explicit note that this is not a
causal claim.

**coach_conversations** / **coach_messages** — AI coach chat history,
including which tool calls were made and what structured data backed
each assistant response (for auditability of "is the AI making this up").

**user_consents** — explicit consent records per data category / usage
(e.g. "share HealthKit sleep data", "use data to generate
recommendations"), with grant/revoke timestamps.

**audit_logs** — security-relevant events (login, data export, account
deletion, consent changes, data access by support/admin tooling if any).

## 3. Indexing & constraints (intent)

- `health_measurements`: composite index on
  `(user_id, metric_type, measured_at)` for time-range queries; unique
  constraint supporting the dedup key above.
- `recommendations`: index on `(user_id, evaluation_status)` for the
  evaluation-engine's polling query.
- `sync_jobs`: index on `(wearable_connection_id, created_at)`.
- All user-owned tables carry a `user_id` foreign key with `ON DELETE
  CASCADE` or an explicit anonymization path to support account
  deletion (see `SECURITY.md`).

## 4. Retention & deletion

- Raw `health_measurements` retained per a configurable default (to be
  decided — see open decisions in `IMPLEMENTATION_PLAN.md`); aggregates
  in `daily_activity_summaries` / `personal_baselines` may be retained
  longer since they are less sensitive once measurement-level detail is
  dropped.
- Account deletion must cascade through all user-owned tables or
  anonymize rows that are needed for aggregate product analytics,
  consistent with the consent under which the data was collected.
