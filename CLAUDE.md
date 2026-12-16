# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project purpose

Adaptive AI fitness coach: wearable-first (Apple HealthKit / Android
Health Connect), establishes personal baselines, runs deterministic
fitness analytics, generates explainable rule-based recommendations,
tracks their outcomes, and refines future recommendations based on what
actually happened. Not a generic wearable dashboard — the
recommendation → outcome → refinement loop is the product.

Full product/architecture context: `docs/PRODUCT_REQUIREMENTS.md`,
`docs/SYSTEM_ARCHITECTURE.md`. Current status: `docs/PROJECT_STATUS.md`
(plain-language summary); technical detail behind it:
`docs/ENGINEERING_LOG.md`.

## Repository structure

```
apps/mobile/     Expo (React Native) + TypeScript app.
  src/screens/        Login, Register, GoalSetup, Home (dashboard +
                       connection/freshness card), ConnectWearable
                       (HealthKit permission + initial backfill flow),
                       SyncedData + MetricReadings (read-only view of
                       stored data per source), Baselines, Trends, Workouts,
                       Running
  src/navigation/     RootNavigator — Auth stack vs. Main stack by auth state
  src/context/        AuthContext (token presence -> isAuthenticated)
  src/integrations/   healthKit.ts — wraps @kingstinct/react-native-healthkit,
                       maps reads onto MeasurementIn/WorkoutIn.
                       healthKitBucketing.ts — pure local-day/night
                       bucketing (unit-tested: `npm test`, runs under two TZs).
                       Sync verified end-to-end on a real iPhone — see
                       docs/PROJECT_STATUS.md.
  src/services/       api.ts (fetch wrapper w/ refresh-on-401), authService,
                       userService, goalsService, tokenStorage (AsyncStorage),
                       wearableConnectionsService, syncService (chunked
                       upload + per-metric error isolation)
  src/types/          mirrors backend Pydantic schemas
  Android Health Connect (Kotlin) integration is not started — Apple
  HealthKit is the Milestone 2 platform (see docs/PROJECT_STATUS.md).
  HealthKit requires an Expo development build, not Expo Go — run
  `npx expo prebuild` before building; `ios/`/`android/` are gitignored
  and regenerated on demand (CNG workflow), never hand-edited.

backend/         FastAPI modular monolith.
  app/core/           Settings (pydantic-settings, reads .env)
  app/db/             SQLAlchemy Base + engine/session
  app/models/         User, UserProfile, FitnessGoal, RefreshToken,
                       WearableConnection, SyncJob, HealthMeasurement, Workout
  app/schemas/        Pydantic request/response models (ingestion.py holds
                       the metric catalog + AGGREGATE_METRIC_TYPES +
                       sanity-bound validation)
  app/security/       password hashing (bcrypt), JWT access tokens,
                       refresh-token hashing
  app/auth/           register/authenticate/issue/refresh/revoke service +
                       get_current_user dependency
  app/ingestion/      dedup-or-update logic for measurements/workouts —
                       see app/schemas/ingestion.py::AGGREGATE_METRIC_TYPES
                       for which metrics update-on-resync vs. skip
  app/repositories/   user-scoped queries (e.g. goals/connections always
                       filtered by owner — this is where cross-user access
                       is blocked)
  app/analytics/      deterministic baselines, trends, workouts, running
                       (pure daily_series/baselines/trends/workouts/
                       workout_dedup/running modules; DB-loading service). Every
                       formula/threshold is in docs/ANALYTICS_METHODOLOGY.md;
                       changing one means bumping METHODOLOGY_VERSION.
  app/api/v1/         auth, users, goals, wearable-connections, sync,
                       health-data (read-only), analytics routers -> api_v1_router
  alembic/            migrations (two so far: initial schema, wearable
                       integration — both generated + verified against
                       real Postgres, see docs/PROJECT_STATUS.md)
  scripts/            seed_demo_data.py — synthetic demo accounts only
  tests/              pytest, SQLite in-memory per test (see tests/conftest.py)

docs/            Architecture, design, and status documentation.
```

Milestone 3 analytics are all built: personal baselines (`baseline-v1`),
recent-vs-normal trends (`trend-v1`), workout frequency/volume
(`workout-v2`, with overlapping-duplicate removal), and running pace
(`running-v1`).
Recommendations and AI coaching modules listed in
`docs/SYSTEM_ARCHITECTURE.md` arrive in Milestones 4-5. Android Health
Connect integration is also not started.

## Technology stack

- Mobile: React Native, TypeScript, Expo tooling (development build
  required once native wearable modules are added — Expo Go cannot
  load custom native modules), native Swift/Kotlin integration modules.
- Backend: Python, FastAPI, Pydantic, SQLAlchemy, Alembic.
- Database: PostgreSQL.
- Background processing: in-process async/scheduled tasks initially;
  Redis + Celery only if a concrete requirement justifies it.
- AI: provider-agnostic LLM integration via an internal abstraction,
  structured tool calling, deterministic analytics kept separate from
  the LLM (the LLM explains, it does not calculate).
- Infra: Docker, environment-based config, cloud-deployable.
- Explicitly avoided in the MVP: microservices, Kafka, Kubernetes,
  Databricks — unless a demonstrated requirement justifies them later.

## Development commands

Backend (from `backend/`):
```
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp ../.env.example ../.env          # first time only; edit as needed
.venv/bin/alembic upgrade head      # apply migrations (needs Postgres running)
.venv/bin/uvicorn app.main:app --reload
.venv/bin/python -m pytest -q       # run the full test suite
.venv/bin/python -m pytest -q tests/test_goals.py::test_create_and_list_goal   # single test
.venv/bin/python -m scripts.seed_demo_data --force   # synthetic demo accounts (see Rule 4 below)
```
`Settings` reads `.env` from either `backend/.env` or the repo-root
`.env` (checked in that order) — see `app/core/config.py`.

Dev environment (from repo root):
```
docker compose up -d db        # Postgres only, for local backend/alembic work
docker compose up --build       # Postgres + containerized backend on :8000
docker compose down
```

Mobile (from `apps/mobile/`):
```
npm install
cp .env.example .env            # set EXPO_PUBLIC_API_URL for your target (see file comments)
npx expo prebuild --platform ios  # regenerate ios/ (needed for HealthKit — Expo Go can't load it)
npx expo start                  # then press i / a / w, or scan the QR code
npx tsc --noEmit                 # type-check
npm test                         # HealthKit bucketing unit tests (node:test, 2 TZs)
npx expo run:ios                 # build + install dev build on a simulator
```
HealthKit testing requires a real build: `npx expo prebuild`, then open
`ios/mobile.xcworkspace` in Xcode (full Xcode, not just Command Line
Tools) and run on a simulator or device signed with your Apple ID.

## Critical architectural decisions

- **Modular monolith, not microservices**, for the backend.
- **HealthKit/Health Connect are native-only**; the backend never
  queries them directly — the mobile app pushes normalized,
  authenticated measurement data to the backend. See
  `docs/SYSTEM_ARCHITECTURE.md` §2.
- **HealthKit access goes through `@kingstinct/react-native-healthkit`
  (Nitro / New Architecture), not a hand-written native Swift module.**
  The original brief called for custom Swift; a maintained community
  bridge was chosen to avoid owning native code. It replaced
  `react-native-health`, which is unmaintained (last release Oct 2024)
  and does not compile against React Native 0.88. Revisit if HealthKit
  needs outgrow what the library exposes.
- **Provider abstractions** at two seams only: wearable data sources
  (common internal measurement representation, see
  `docs/DATA_DICTIONARY.md`) and the LLM provider.
- **Deterministic analytics, non-deterministic explanation**: every
  number a user sees or the AI coach discusses comes from documented
  Python analytics formulas with full provenance; the LLM never
  invents or independently calculates a measurement.
- **Rule-based recommendation engine before any ML/RL.** Adaptiveness
  in the MVP comes from tracking recommendation outcomes and refining
  rule selection/parameters — not from training a model.
- **Recommendations never claim causation** — outcome evaluation
  records whether an expected direction occurred, explicitly not that
  the recommendation caused it.

## Security constraints

- All data access scoped to the authenticated user; no endpoint or AI
  tool call may read another user's data.
- No raw health measurement values, tokens, or passwords in logs.
- No secrets committed to source control.
- No medical/diagnostic claims anywhere in product copy, recommendation
  text, or AI coach responses.
- Full detail: `docs/SECURITY.md`.

## Testing requirements

Automated tests required for auth/authorization, ingestion
(deduplication, unit/timezone handling), baseline and analytics
calculations, recommendation generation and evaluation, AI tool access
scoping, and the edge cases listed in `docs/IMPLEMENTATION_PLAN.md` and
the master instructions (missing data, conflicting sources, duplicate
data, late-arriving measurements, invalid values, timezone changes,
insufficient coverage). Use synthetic test datasets, clearly separated
from any demo-mode data shown in the app.

## Working agreement

- Inspect before implementing; never overwrite working code without
  understanding it first.
- Implement one milestone at a time (see `docs/IMPLEMENTATION_PLAN.md`);
  don't mark a feature complete just because code was generated for it
  — tests must pass and the feature must actually work.
- Label mock implementations, incomplete integrations, and experimental
  features clearly; never present synthetic/demo data as real user data.
- Keep this file concise; put detailed plans and design docs in `docs/`.
- Update `docs/PROJECT_STATUS.md` as milestones progress — keep it
  plain-language for non-engineers; put paths, errors, and workarounds
  in `docs/ENGINEERING_LOG.md`.
