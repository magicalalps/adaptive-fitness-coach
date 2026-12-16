# API Specification — Adaptive AI Fitness Coach

Status: Draft (Milestone 0) — structural intent only; FastAPI's
auto-generated OpenAPI schema becomes the canonical, authoritative spec
once endpoints exist.
Last updated: 2026-11-12

## 1. Conventions

- All endpoints versioned under `/api/v1/`.
- JSON request/response bodies, validated with Pydantic schemas distinct
  from SQLAlchemy models (API shape must not leak ORM internals).
- Auth: bearer JWT access token + refresh token, issued by the `auth`
  module. Every non-public endpoint requires a valid token; handlers
  scope all queries to the authenticated `user_id` — there is no
  endpoint that accepts an arbitrary user ID from the client for reading
  another user's data.
- Pagination: cursor or offset/limit (decide in Milestone 1) with a
  consistent envelope (`items`, `next_cursor` or `total`/`limit`/
  `offset`).
- Errors: consistent JSON error shape (`error.code`, `error.message`,
  `error.details`), standard HTTP status codes, no stack traces or raw
  exception text in production responses.
- Rate limiting applied at the API gateway/middleware level, with
  stricter limits on auth and AI coach endpoints.

## 2. Resource groups (mapped to backend modules)

| Group | Module | Examples |
|---|---|---|
| Auth | `auth` | register, login, refresh, logout |
| Users & profile | `users` | get/update profile, delete account |
| Goals | `users` | CRUD `fitness_goals` |
| Wearable connections | `integrations` | start/complete OAuth-or-device-auth flow, list connections, revoke |
| Sync | `ingestion` | mobile app pushes normalized measurement batches; sync status |
| Analytics | `analytics` | baselines, trends per metric category |
| Recommendations | `recommendations` | list, detail, submit user feedback |
| AI coach | `ai` | conversations, send message (triggers tool-calling flow) |
| Consent & privacy | `security` | consent records, data export, account deletion request |

## 3. Ingestion endpoint shape (illustrative)

The mobile app is the only client that calls ingestion endpoints (the
backend never pulls from HealthKit/Health Connect directly — see
`SYSTEM_ARCHITECTURE.md` §2).

```
POST /api/v1/sync/measurements
{
  "connection_id": "uuid",
  "sync_type": "incremental" | "backfill",
  "measurements": [
    {
      "metric_type": "resting_heart_rate",
      "value": 52,
      "unit": "bpm",
      "source_platform": "apple_healthkit",
      "source_device": "Apple Watch Series 9",
      "measured_at": "2026-11-10T07:15:00Z",
      "original_source_id": "...",
      "measurement_type": "measured",
      "metadata": {}
    }
  ]
}
```

Response includes per-record accept/duplicate/reject status so the app
can show accurate sync results rather than assuming success.

## 4. AI coach endpoint shape (illustrative)

```
POST /api/v1/ai/conversations/{id}/messages
{ "message": "How has my running performance changed?" }
```

Server-side flow: intent interpretation → scoped analytics/baseline/
recommendation tool calls (user_id injected server-side, never
client-supplied) → structured tool results → LLM composes explanation →
response is validated (e.g. checked against the structured data it
claims to reference) before being returned. Full flow diagram in
`SYSTEM_ARCHITECTURE.md`.

## 5. Open items for Milestone 1

- Final pagination style.
- Whether wearable auth flows are OS-native-permission-only (HealthKit/
  Health Connect don't use OAuth in the traditional sense) vs. a
  separate token exchange — needs to be nailed down per platform.
- API rate limit thresholds.
