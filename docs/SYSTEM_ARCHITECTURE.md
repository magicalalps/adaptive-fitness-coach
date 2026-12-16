# System Architecture — Adaptive AI Fitness Coach

Status: Draft (Milestone 0)
Last updated: 2026-11-12

## 1. Shape of the system

Modular monolith backend, native-integrated mobile client, provider
abstractions at the two points where third parties are unavoidable:
wearable data sources and the LLM.

```mermaid
flowchart LR
    subgraph Device["Wearable / Phone OS"]
        HK[Apple HealthKit]
        HC[Android Health Connect]
    end

    subgraph Mobile["React Native App"]
        NativeMod[Native integration modules\n(Swift / Kotlin)]
        UI[Screens / Services / Stores]
    end

    subgraph Backend["FastAPI Modular Monolith"]
        Ingestion[Ingestion API]
        Normalize[Normalization layer]
        DB[(PostgreSQL)]
        Baseline[Baseline engine]
        Analytics[Fitness intelligence engine]
        Reco[Recommendation engine]
        AICoach[AI coach orchestrator]
        LLM[LLM provider\n(abstracted)]
    end

    HK --> NativeMod
    HC --> NativeMod
    NativeMod --> UI
    UI -- authenticated sync --> Ingestion
    Ingestion --> Normalize --> DB
    DB --> Baseline --> Analytics --> Reco
    Reco --> DB
    UI -- questions --> AICoach
    AICoach -- tool calls --> Analytics
    AICoach -- tool calls --> Baseline
    AICoach -- tool calls --> Reco
    AICoach --> LLM
    LLM --> AICoach
    AICoach --> UI
```

## 2. Why these choices

**Modular monolith, not microservices.** One deployable backend with
clearly separated modules (`auth`, `ingestion`, `analytics`,
`recommendations`, `ai`, ...). Microservices/Kafka/Kubernetes add
operational cost with no MVP benefit — revisit only if a specific module
demonstrably needs independent scaling.

**HealthKit/Health Connect are native, not REST.** The backend cannot
query a user's HealthKit or Health Connect store directly. The mobile app
reads data via native Swift/Kotlin modules and pushes authorized,
normalized measurements to the backend over an authenticated API. This is
a one-way, user-initiated push, not a backend-pull integration.

**Provider abstraction at two seams.**
- *Wearable data source interface* — a common internal representation
  (see `DATA_DICTIONARY.md`) so Garmin/WHOOP/Oura/Fitbit/Strava can be
  added later without touching analytics or recommendation code.
- *LLM provider interface* — the AI coach calls an internal abstraction,
  not a specific vendor SDK directly, so the provider can change without
  rewriting the coaching logic.

**Deterministic analytics separate from the LLM.** All numbers shown to
the user or reasoned about by the AI coach come from Python analytics
modules with documented formulas. The LLM explains and converses; it does
not calculate. This is what makes recommendations explainable and
auditable instead of a black box.

**Rule-based recommendation engine before any ML.** The MVP's
"adaptiveness" comes from tracking recommendations against observed
outcomes and refining future rule parameters/selection — not from
training a model. See `IMPLEMENTATION_PLAN.md` Milestone 5.

## 3. Components

### Mobile app (`apps/mobile`)
- React Native + TypeScript.
- Expo tooling where compatible; a development build (not Expo Go) is
  required once native HealthKit/Health Connect modules are added — Expo
  Go cannot load custom native modules.
- Native Swift module wraps HealthKit; native Kotlin module wraps Health
  Connect. Both expose the same JS-facing interface so app code is
  platform-agnostic above that boundary.
- Screens listed in `PRODUCT_REQUIREMENTS.md` / Milestone plan.

### Backend (`backend`)
- FastAPI + Pydantic for the API layer, SQLAlchemy + Alembic for
  persistence, PostgreSQL as the database.
- Module boundaries mirror the directory structure in this repo's root
  `CLAUDE.md` (`api`, `auth`, `users`, `integrations`, `ingestion`,
  `models`, `schemas`, `repositories`, `analytics`, `recommendations`,
  `ai`, `tasks`, `security`).
- Background processing starts as simple async tasks / scheduled jobs in
  the FastAPI process; Redis + Celery are introduced only when a real
  requirement (e.g. heavy backfill volume) justifies the operational
  cost.

### AI coach
- Tool-calling architecture: user question → intent interpretation →
  authenticated data retrieval → analytics tool execution → structured
  result → LLM explanation → validated response. Detailed in
  `API_SPECIFICATION.md` and the AI coach module design.
- The LLM is never given direct database access and cannot retrieve
  another user's data — tool calls are scoped to the authenticated
  user's ID server-side.

## 4. Deployment

- Local/dev: Docker Compose (Postgres + backend; mobile runs via local
  dev build / simulator / device).
- Environment-based configuration (`.env`), no secrets in source control.
- Target architecture is cloud-deployable (containerized backend +
  managed Postgres) without committing to a specific cloud provider yet
  — see open decisions in `IMPLEMENTATION_PLAN.md`.

## 5. Data flow for a sync (summary)

1. User grants HealthKit/Health Connect permission in the mobile app.
2. Native module reads authorized data (respecting OS-level scoping).
3. App performs an incremental sync (new/changed records since last
   successful sync) or a historical backfill, and pushes normalized
   records to the backend ingestion API.
4. Ingestion layer deduplicates (by source + original source identifier),
   normalizes units/timezones, and writes `health_measurements`.
5. Baseline and analytics engines recompute on a schedule or on-demand
   when new data for a user arrives.
6. Recommendation engine evaluates whether a new recommendation is
   warranted and records it with full provenance.
