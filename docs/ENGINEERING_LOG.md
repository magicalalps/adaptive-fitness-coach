# Engineering Log — Adaptive AI Fitness Coach

Detailed technical record behind `docs/PROJECT_STATUS.md`: file paths,
exact errors, workarounds, and verification evidence. The status doc is
the human-readable summary; this file is the reference for developers.

Entries are kept as written at the time (newest notes appended within
each section).

## 2026-12-16 — "Sync now" failed with "Authorization not determined"

- Cause: the free Personal Team provisioning profile (7-day lifetime)
  expired 2026-12-15, so the app had to be rebuilt and reinstalled, and
  iOS reset its HealthKit permission. The backend connection still
  existed, so Home showed only "Sync now", which never requested
  permission (only `ConnectWearableScreen` did).
- Fix: `HomeScreen.tsx::handleSyncNow` now calls
  `healthKit.requestAuthorization()` before syncing. iOS only shows the
  sheet when permission is undetermined, so routine syncs are unaffected.
- Verified on the iPhone 17: incremental sync uploaded 13 measurement
  batches + 1 workout batch, all HTTP 200. The new
  measurements were stored, and sync_jobs show `succeeded`.
- Device notes: an expired profile doesn't appear under VPN & Device
  Management at all; rebuild (`expo run:ios --device`) and trust again.
  This app is a plain debug build (no `expo-dev-client`), so the Metro
  host is baked in at build time (`mobile.app/ip.txt`). Changing networks
  (e.g. to the iPhone hotspot) needs a rebuild, or
  the app shows "No script URL provided".

## 2026-12-08 — Milestone 3 slice 4: running pace (`running-v1`) + duplicate workouts (`workout-v2`)

- Found while designing pace: two `run` workouts for one session, where a
  longer record fully contained a shorter one of about the same distance.
  Both were `apple_healthkit` with distinct HK UUIDs, so ingestion stored
  both. Almost certainly two apps writing the same session. The shorter,
  faster record was confirmed as the real one.
- `app/analytics/workout_dedup.py` (pure): same type + same platform +
  overlap ≥50% of the shorter; union-find for chains; keep the highest
  speed if there's distance, else the longest; ties by start, then id.
  Analytics-only: stored rows are untouched.
- `workout-v1` → **`workout-v2`**: dedupe before weekly summaries;
  `WeekSummary.duplicates_excluded` ({excluded: kept}) added to the
  API. Checked on device data: the duplicated session is now counted once.
- `app/analytics/running.py` (pure): windows list 56d, baseline 28d,
  recent 14d (≥2 runs), reference the 28d before (≥3 runs); exclusions
  `duplicate`/`no_distance`/`too_short` (<1 km)/`implausible_pace`
  (outside 150–900 s/km); `classify_pace` (lower = faster); single
  source = most runs. `WorkoutRow` gained an optional
  `average_heart_rate_bpm`.
- `service.compute_running_analytics` (shared `_load_workouts` and
  `_padded` helpers); `GET /api/v1/analytics/running`.
- Tests: `tests/test_running.py` (26: the dedup rules incl. one
  record containing another, the 50% boundary, type/source isolation, chains, order
  independence; workout-v2 counting; pace formula, exclusions,
  confidence by run count, faster classification, insufficient
  reasons, single source; API incl. isolation). Suite: 146 passed.
- Checked against device data. Values omitted here because they are personal health data.
- Mobile: `screens/RunningScreen.tsx` (pace card + run list with
  struck-through excluded runs and reasons); `formatPace` util;
  "Your running" Home tile; Workouts week rows show a
  "duplicate recording ignored" note. `tsc` clean, bundle builds.
- Follow-up idea, not done: capture the HealthKit
  `sourceRevision.source.name` into workout `metadata` at sync time, so
  dedup can prefer a specific app.

## 2026-12-08 — Milestone 3 slice 3: workout frequency + weekly volume (`workout-v1`)

- Spec added to `docs/ANALYTICS_METHODOLOGY.md` before the code.
- Design driver from device data: a watch may be set up later than the
  phone. Weeks before that have iPhone steps but no workout capability,
  so counting them as 0 workouts would produce a false-low baseline.
  Coverage is therefore "≥4 days
  with `heart_rate` from the chosen source", not "any data".
- `app/analytics/workouts.py` (pure): `week_ranges` (8 × 7-day blocks
  ending `as_of - 1`), `summarize_weeks` (counts, minutes, distance,
  `by_type`, `workout_ids`), `_measure_result` (baseline = last 4
  covered weeks with ≥3 needed; trend = last week vs the 4 before,
  reusing `trends.classify` and `baselines.compute_stats`).
  `choose_workout_source`: most workouts, tie → alphabetical; falls back
  to most tracked days if there are no workouts.
- Repos: `workouts.list_in_range`, `health_measurements.list_timestamps`
  (loads `(source, measured_at)` only, not every value).
  `service.compute_workouts`. Endpoint `GET /api/v1/analytics/workouts`.
- Tests: `tests/test_workout_analytics.py` (18). Suite: 120 passed.
- Checked against device data. Values omitted here because they are personal health data.
- Isolation sanity check: readings from a separate smoke-test account
  correctly didn't count toward another user's coverage.
- Mobile: `screens/WorkoutsScreen.tsx` (two measure cards with an
  8-week bar chart where uncovered weeks render as a flat grey line,
  plus a week-by-week list). Home: the four data buttons became a 2×2
  tile grid; stale "baselines arrive later" note updated.

## 2026-12-08 — Milestone 3 slice 2: trends (`trend-v1`)

- Spec added to `docs/ANALYTICS_METHODOLOGY.md` before the code.
- `app/analytics/trends.py` (pure): recent window = 7 days ending
  `as_of - 1`; reference = the 28 days before that (no overlap).
  `recent_median` needs ≥4 days; reference reuses
  `baselines.compute_stats` and needs ≥14 days. Direction compares
  `recent_median` with reference p25/p75 (inclusive = `in_line`).
  `choose_source` runs over the combined 35-day span.
  `insufficient_reason` ∈ recent/reference/both.
- `app/analytics/service.py`: shared `_load_rows` (user-scoped, padded
  ±1 day) used by `compute_all_baselines` and `compute_all_trends`.
  `app/api/v1/analytics.py`: shared `_resolve_as_of` (future → 422)
  and `GET /api/v1/analytics/trends`.
- Tests: `tests/test_trends.py` (17: windows, classification
  boundaries, change/change_pct, no leakage of recent into reference,
  odd-day robustness, every insufficient reason, provenance ordering,
  single source across windows, determinism, API incl. auth, isolation,
  future `as_of`). Suite: 102 passed.
- Checked against device data. Values omitted here because they are personal health data.
- Verified `user_profiles.timezone` is set from the device, so the mobile
  timezone sync from slice 1 works on device.
- Mobile: `screens/TrendsScreen.tsx`. A View-based bar strip with no
  chart dependency: one slot per day, recent 7 days darker, p25–p75
  band shaded. "Your trends" button on Home. `tsc` clean, bundle builds.

## 2026-12-08 — Milestone 3 slice 1: personal baselines (`baseline-v1`)

- Methodology documented first: `docs/ANALYTICS_METHODOLOGY.md`.
- Sleep sparsity resolved: it reflected how many nights were tracked,
  so it's not an ingestion/bucketing bug.
- `app/analytics/daily_series.py` (pure): rows → one value per local day
  per source. `resting_heart_rate`/`hrv` = median of the day's
  readings; `steps`/`sleep_duration` = stored daily row (freshest
  `ingested_at` wins on collision). Naive datetimes (SQLite) treated as
  UTC. `choose_source`: most days in window, tie → alphabetical.
- `app/analytics/baselines.py` (pure): window = 28 days ending
  `as_of - 1`; <14 days → `insufficient_data` with `stats = None`;
  14–20 moderate; ≥21 high. Stats: median, p25/p75 (`quantiles`
  inclusive), mean, 1.4826×MAD, min, max, rounded to 1 dp.
- `app/analytics/service.py`: loads the user's rows via
  `health_measurements.list_in_range` (user-scoped, padded ±1 day,
  exact local-day filtering in the pure layer).
- `GET /api/v1/analytics/baselines?as_of=YYYY-MM-DD` (`app/api/v1/analytics.py`,
  `app/schemas/analytics.py`). Default `as_of` = today in the profile
  timezone; future dates → 422. Returns `daily_values` for provenance.
- Baselines are computed on request, not persisted. `personal_baselines`
  snapshots are deferred to Milestone 4, when recommendations need to
  record what they relied on.
- **Timezone gap found and fixed:** `user_profiles.timezone` was `UTC`
  because the app never set it. That would have
  split HRV/RHR days at 05:30 IST. `UserProfileUpdate.timezone` now
  validated as IANA (`zoneinfo`); mobile `syncProfileTimezone()` PATCHes
  the device zone on Home focus.
- Tests: `tests/test_baselines.py` (pure; thresholds incl. 13/14/20/21
  boundaries, today/out-of-window exclusion, outlier robustness,
  determinism, local-day grouping IST vs UTC, naive datetimes,
  same-day collision, late-arriving data, source conflict + tie) and
  `tests/test_analytics_api.py` (auth, coverage end to end, default
  `as_of`, future `as_of`, cross-user isolation, timezone validation).
  Suite: 85 passed.
- Checked against device data. Values omitted here because they are personal health data.
  Steps daily totals are fractional, since HealthKit sums step-count
  samples, and the app display rounds them.
- Mobile: `screens/BaselinesScreen.tsx` (cards with confidence badge,
  coverage bar, "not enough data" state, expandable daily values),
  `services/analyticsService.ts`, `types/analytics.ts`; "Your baselines"
  button on Home. `tsc` clean, bundle builds. Not yet viewed on device
  at time of writing.

## 2026-12-08 — Read-only "View synced data" screen

- Backend: `app/api/v1/health_data.py` — `GET /api/v1/health-data/summary`,
  `/measurements` (per `metric_type`, newest first, `limit` ≤ 500 +
  `offset`), `/workouts`. `source_platform` is a required query param;
  every query filters on `current_user.id`. Schemas in
  `app/schemas/health_data.py`; read queries appended to
  `app/repositories/{health_measurements,workouts}.py`. Returns stored
  values only — no aggregation or derived numbers.
- Tests: `tests/test_health_data.py` (8 tests: auth required, cross-user
  isolation, source filtering, ordering/pagination, empty state,
  validation). Suite: 56 passed.
- Mobile: `screens/SyncedDataScreen.tsx` (per-metric summary cards +
  10 latest workouts, pull to refresh), `screens/MetricReadingsScreen.tsx`
  (paged list of readings, 50 per page), `services/healthDataService.ts`,
  `types/healthData.ts`, `utils/healthDataFormat.ts` (display-only unit
  formatting). Entry point: "View synced data" button on Home.
  `tsc --noEmit` clean; iOS bundle builds. Not yet eyeballed on device
  at time of writing.
- Note: Metro started with `CI=1` disables reloads — start it without
  `CI` when iterating on device.

## Milestone history


**Milestone 0 — Project foundation.** Architecture package approved.

**Milestone 1 — Working application foundation.** Auth, user profiles,
fitness goals CRUD, Docker dev environment, synthetic demo dataset,
Expo mobile shell (Login/Register/GoalSetup/Home). See git history /
earlier status for detail — superseded by Milestone 2 below.

**Milestone 2 — Wearable integration (Apple HealthKit).** Complete and
verified on a real iPhone 17 against real HealthKit data, all 8 metric
types plus workouts (2026-11-17 and 2026-12-08 — see "Known issues").

Platform order changed 2026-11-13: Apple HealthKit first instead of
Android Health Connect (primary test device is now Apple) — this also
resolved the earlier TestFlight/Android mismatch flagged in Milestone 0.

- **Backend ingestion pipeline** (`backend/app/ingestion/`,
  `app/api/v1/{wearable_connections,sync}.py`): wearable connection
  lifecycle (connect/list/disconnect, idempotent per platform),
  `POST /sync/measurements` and `POST /sync/workouts` with:
  - Dedup by `(user_id, metric_type, source_platform,
    original_source_id)` — except daily-aggregate metrics (`steps`,
    `distance`, `active_minutes`, `sleep_duration`), which **update**
    the stored value on resync instead of being skipped, since the
    source recomputes these as more of a day's data arrives. Point-
    sample metrics (`heart_rate`, `resting_heart_rate`, `hrv`,
    `vo2_max`) always skip on resync (immutable once recorded). See
    `app/schemas/ingestion.py::AGGREGATE_METRIC_TYPES`.
  - Per-record sanity-bound rejection (e.g. resting HR of 400bpm) without
    failing the whole batch.
  - Timezone-aware timestamp enforcement (naive timestamps rejected).
  - Cross-user isolation and inactive-connection rejection (409).
  - `SyncJob` audit trail per attempt (received/ingested/duplicate/
    rejected counts).
  48 pytest tests pass (28 from Milestone 1 + 20 new). Verified
  end-to-end against real Postgres: migration
  `backend/alembic/versions/6081b44e256c_wearable_integration.py`
  generated via autogenerate, applied, `alembic check` confirms zero
  drift, and a live smoke test (connect → sync measurements → sync
  workouts → check connection freshness) succeeded over HTTP.
- **Database**: `wearable_connections`, `sync_jobs`,
  `health_measurements`, `workouts` tables live. Two deviations from
  the original Milestone 0 design, documented in
  `docs/DATABASE_DESIGN.md` Milestone 2 addendum: no standalone
  `data_sources` table (plain validated string instead), and sleep is
  stored as scalar `sleep_duration` rows rather than a `sleep_sessions`
  table with stage detail (deferred to Milestone 3).
- **Mobile** (`apps/mobile/src/`):
  - `integrations/healthKit.ts` — wraps `@kingstinct/react-native-healthkit`
    (replaced `react-native-health` on 2026-11-13 — see decisions log),
    reading
    steps/distance/active minutes/resting HR/HR/HRV/VO2 max/sleep/
    workouts and mapping them onto the backend's `MeasurementIn`/
    `WorkoutIn` shapes.
  - `services/syncService.ts` — orchestrates reads + chunked upload,
    isolates per-metric read failures so one failing permission doesn't
    block the whole sync.
  - `services/wearableConnectionsService.ts` — connect/list/disconnect.
  - `screens/ConnectWearableScreen.tsx` — permission request + initial
    30-day backfill, with progress/error states.
  - `screens/HomeScreen.tsx` — now shows connection status, last-synced
    freshness, and a manual "Sync now" (incremental) action.
  - `app.json` — `@kingstinct/react-native-healthkit`'s Expo config
    plugin wired in (read-only usage string, no background delivery).
  - `integrations/healthKitBucketing.ts` + `tests/` — local-day and
    noon-to-noon sleep-night bucketing, multi-source sleep de-dup,
    incremental-range widening. `npm test` runs it under
    America/New_York (DST) and Asia/Kolkata (UTC+05:30).
  - Type-checks clean, bundles clean for iOS (867 modules).
  - **The HealthKit config plugin was verified for real**: ran
    `npx expo prebuild --platform ios` in this session and confirmed
    `NSHealthShareUsageDescription`/`NSHealthUpdateUsageDescription`
    landed in the generated `Info.plist` and
    `com.apple.developer.healthkit` + `.access` landed in the generated
    entitlements file. The generated `ios/` directory was then removed
    (it's gitignored and regenerated on demand — CNG workflow, not
    committed).

## Device testing, known issues, and fixes

- **2026-11-13 — iOS build verified, HealthKit sync not yet.** With
  full Xcode 27.2 + iOS 27.2 simulator runtime + CocoaPods 1.17
  installed: `npx expo run:ios` builds, installs, and launches on the
  iPhone 18 Pro simulator (login screen renders against the local
  backend). Still **not** verified: the permission prompt, backfill and
  incremental sync against Health data, and rows landing in Postgres.
  The simulator's Health app starts empty — add sample data there, or
  test on a real iPhone, before trusting the numbers.
- **2026-11-17 — verified on a real iPhone 17** (free Personal Team
  signing, team + bundle id `com.rahulranjan.adaptivefitnesscoach`
  in app.json; API reached via `http://<mac>.local:8000`). Backfill sent
  its measurements with 0 rejected: steps + distance keyed by
  IST-local day (`measured_at` = 18:30Z), heart rate / HRV / resting HR
  samples; incremental syncs re-send only today's aggregates (as
  duplicates). Not yet exercised with real data: sleep stages, Apple
  Exercise Time, VO2 max, workouts — the test phone had no Apple Watch
  history. iPhone-only sleep tracking records only `inBed`, which is
  deliberately not counted as sleep.
- **2026-12-08 — re-verified on the real iPhone 17, now with Apple
  Watch history.** Fresh dev build installed, login + goal creation +
  backfill + incremental sync all succeeded: 17 measurement uploads and
  1 workout upload, all HTTP 200, no backend errors; one expired access
  token was refreshed transparently (401 → `/auth/refresh` → retry OK).
  Rows now in Postgres for every metric type, including the ones not
  exercised on 2026-11-17, plus workouts.
- Expo SDK 58's `Expo` module requires iOS 17.0, but the generated
  project defaulted to 16.4, so device builds failed
  (`compiling for iOS 16.4, but module 'Expo' has a minimum deployment
  target of iOS 17.0`). Fixed 2026-12-08 by adding `expo-build-properties`
  with `ios.deploymentTarget: "17.0"` in `app.json`, so it survives
  `prebuild`.
- Device builds from the CLI need the signing key approved once via an
  Xcode GUI build ("Always Allow"), else codesign fails with
  `errSecInternalComponent`. If `expo run:ios --device` reports "No
  profiles for 'com.rahulranjan.adaptivefitnesscoach'", build once with
  `xcodebuild ... -allowProvisioningUpdates` to let Xcode create the
  profile. First launch of a free-team build needs Settings → General →
  VPN & Device Management → Trust. Free-team builds expire after 7 days.
- Issues found and fixed this session, by reading library source
  before running anything:
  - `react-native-health` 1.19 does not compile against RN 0.88
    (`-[RCTCallableJSModules setBridge:]` removed). Switched libraries.
  - It also returned workout distance in **miles** and its "daily"
    methods returned **hourly** buckets by default — moot after the
    switch, but the bucketing code is now independent of either.
  - Incremental sync from mid-day would have overwritten full-day
    aggregates with partial ones (aggregates update on resync) — query
    start is now widened to local midnight / start of the sleep night.
  - Sleep was bucketed by UTC date (splits every night at 05:30 in
    IST) and summed overlapping iPhone + Watch intervals — now local
    noon-to-noon nights with interval union.
- `httpx`-via-`starlette.testclient` deprecation warning in the backend
  test suite (cosmetic; not a failure).
- Local Postgres (Docker container `adaptive-fitness-coach-db-1`)
  holds the 3 synthetic demo accounts **and real HealthKit data synced
  from the test iPhone** (one real user account) — keep it out of seed
  data, fixtures, and anything shared. Run
  `docker compose down` from the repo root when done, or leave it
  running to keep testing.

## Important decisions log

- Auth: custom JWT access tokens (15 min) + rotating, hashed refresh
  tokens (30 days) in a `refresh_tokens` table (addition over the
  original ER diagram — needed for server-side revocation).
- Enums (goal type/status, metric type, source platform, measurement
  type, units preference) are validated at the Pydantic layer and
  stored as plain strings in Postgres, not native DB enums or lookup
  tables — simpler migrations, acceptable for MVP scale.
- Hosting: local-only for now (no cloud provider chosen) — Docker
  Compose is the only deployment target through at least Milestone 5.
- HealthKit integration uses a community library rather than a
  hand-written native Swift module. Originally `react-native-health`;
  on 2026-11-13 switched to `@kingstinct/react-native-healthkit`
  (v16.2, Nitro/New Architecture, actively maintained) after
  `react-native-health` failed to compile against RN 0.88 (user chose
  switching over patching it or writing a custom Swift module).
- Daily-aggregate metrics (steps/distance/active_minutes/sleep_duration)
  update on resync; point-sample metrics (heart_rate/resting_heart_rate/
  hrv/vo2_max) always dedup-skip on resync. This wasn't in the original
  design — added because HealthKit recomputes daily totals throughout
  the day, and skip-only dedup would have silently gone stale.
