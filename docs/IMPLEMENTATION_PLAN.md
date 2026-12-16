# Implementation Plan — Adaptive AI Fitness Coach

Status: Draft (Milestone 0)
Last updated: 2026-11-12

## 1. Milestones

Each milestone's Definition of Done (applies to all): functionality
implemented, relevant automated tests pass, no known critical errors,
documentation updated, limitations recorded, app runnable from
documented instructions.

### Milestone 0 — Project foundation (this milestone)
- Inspect repository (done — repo was empty).
- Produce architecture docs (this package).
- Create root `CLAUDE.md`.
- Establish project structure and dev environment — deferred to the
  start of Milestone 1, since it involves creating real (if minimal)
  application scaffolding, and the master instructions require
  architecture approval first.

Exit criteria: user reviews and approves this architecture package.

### Milestone 1 — Working application foundation (done)
- Repository scaffolding per `SYSTEM_ARCHITECTURE.md` structure.
- Docker Compose dev environment (Postgres + backend).
- Auth (register/login/refresh), user profiles, fitness goals CRUD.
- Initial mobile navigation shell + auth screens + goal setup screen.
- Synthetic demo dataset, explicitly labelled as demo-only, usable only
  in a demo environment flag.

### Milestone 2 — Wearable integration (done — verified on a real iPhone, see docs/PROJECT_STATUS.md)
- Apple HealthKit integration end-to-end (primary test device is Apple;
  Android Health Connect follows later using the same provider
  abstraction — see `SYSTEM_ARCHITECTURE.md` §2).
- Permission request flow, historical backfill, incremental sync.
- Normalization + storage per `DATA_DICTIONARY.md`.
- Sync status / data freshness surfaced in the app.

### Milestone 3 — Fitness analytics (all parts built and tested — see docs/ANALYTICS_METHODOLOGY.md)
- Personal baseline engine (resting HR, HRV, sleep, steps, workout
  frequency, running pace, weekly volume).
- Sleep, cardiovascular, activity trend analytics.
- Workout history and running performance views.

### Milestone 4 — AI coaching
- Analytics tool interfaces for the LLM to call.
- LLM provider integration (abstracted).
- Grounded explanations with output validation.
- Recommendation generation + storage; user feedback capture.

### Milestone 5 — Adaptive feedback
- Observation of subsequent outcomes after a recommendation's expected
  observation period.
- Evaluation logic (did the expected direction occur — explicitly not
  framed as causal proof).
- Refinement of future recommendation selection based on accumulated
  evaluations.
- Consistency/reliability testing of the loop.

### Milestone 6 — Controlled MVP release
- Security testing pass.
- Real mobile device testing (HealthKit/Health Connect cannot be fully
  validated on a simulator).
- Error monitoring, product analytics instrumentation.
- Limited real-user testing.

## 2. Risk register

| Risk | Impact | Mitigation |
|---|---|---|
| Expo Go cannot load custom native HealthKit/Health Connect modules | Blocks Milestone 2 if not planned for | Use an Expo development build or bare workflow from the start of mobile scaffolding, not discovered later |
| HealthKit/Health Connect require real devices for meaningful testing | Slows Milestone 2/6 | Budget real-device test time explicitly; simulator testing only validates UI, not data flow |
| Cross-brand measurement methodology differences (once more sources added) | Could silently produce misleading baselines | MVP scope limits to two sources precisely to defer this; document the limitation when expanding |
| Recommendation engine implying causation | Product credibility / trust risk, principle violation | Copy and evaluation-record schema explicitly separate "expected direction observed" from "caused by" |
| LLM cost/latency on AI coach | Budget and UX risk | Token monitoring + rate limiting from Milestone 4; deterministic analytics minimize what must go through the LLM |
| Insufficient historical data producing false-confidence outputs | Trust risk | Baseline engine enforces coverage thresholds before presenting a baseline, per `DATA_DICTIONARY.md` §5 |
| App store review (HealthKit usage disclosure, data use policy) | Could delay distribution for Milestone 6 user testing | Plan for TestFlight / internal testing track rather than public store listing for initial user testing |

## 3. Open decisions requiring your input

These block or shape Milestone 1+ and should be resolved before (or
explicitly deferred during) approval:

1. **Cloud provider / hosting** for backend + Postgres in deployed
   environments (AWS/GCP/Azure/other, or defer entirely and stay
   local-only through Milestone 5): Stay Local Only
2. **LLM provider and model** for the AI coach (the architecture is
   provider-agnostic, but Milestone 4 needs a concrete choice to build
   against):
3. **Auth approach**: build simple custom auth (JWT, as assumed in
   `API_SPECIFICATION.md`) vs. an external provider (Auth0/Clerk/
   Supabase Auth) to save implementation time : Simple Custom auth
4. **Milestone 2 platform order**: Apple HealthKit first or Android
   Health Connect first — pick based on your primary test device:
   Apple HealthKit (changed 2026-11-13 — primary test device is now
   Apple; this also resolves the earlier TestFlight/Android mismatch
   noted in Milestone 0, since TestFlight is iOS-only)
5. **React Native build strategy**: Expo development build (managed,
   still supports custom native modules via config plugins / prebuild)
   vs. fully bare React Native workflow: Expo development build
6. **Distribution for Milestone 6 user testing**: TestFlight / Play
   Internal Testing vs. physical device installs only: Test Flight
7. **Default data retention period** for raw measurements (affects
   `DATABASE_DESIGN.md` §4 and `SECURITY.md` §5).
8. **Target regulatory posture**: is GDPR/CCPA-level handling required
   for the initial test group, or is this strictly a closed internal
   pilot for now?: No, not yet


None of these block writing documentation, but #3–#5 materially change
Milestone 1 scaffolding, so resolving them before Milestone 1 starts
avoids rework.
