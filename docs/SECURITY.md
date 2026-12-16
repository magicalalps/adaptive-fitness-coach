# Security & Privacy — Adaptive AI Fitness Coach

Status: Draft (Milestone 0)
Last updated: 2026-11-12

## 1. Data classification

Wearable-derived health data (heart rate, HRV, sleep stages, workouts,
etc.) is treated as sensitive personal data throughout the system —
in transit, at rest, in logs, and in AI prompts.

## 2. Controls

- **Transport**: TLS everywhere (mobile ↔ backend, backend ↔ database,
  backend ↔ LLM provider).
- **At rest**: database-level encryption at rest (managed Postgres
  provider feature, or disk-level encryption in self-hosted dev); no
  plaintext secrets in config files committed to source control.
- **Secrets management**: environment variables for local dev
  (`.env`, git-ignored), a proper secret manager (cloud provider's) for
  deployed environments. Secrets are never logged.
- **Auth**: password hashing with a modern algorithm (e.g. argon2/
  bcrypt), short-lived access tokens + refresh tokens, standard session
  invalidation on logout/password change.
- **Authorization**: every data-access path is scoped to the
  authenticated user's own `user_id`, enforced in the repository/query
  layer, not just the API layer — including every tool the AI coach can
  call. No endpoint accepts a client-supplied user ID for reads.
- **Consent**: `user_consents` records what the user agreed to and when
  (e.g. HealthKit data use, AI processing of that data for
  recommendations). Features that use a data category must check
  consent before acting on it.
- **Audit logging**: security-relevant events (login, data export,
  deletion request, consent change) recorded in `audit_logs`, without
  embedding the sensitive health values themselves.
- **Logging discipline**: application logs must never contain raw
  health measurement values, tokens, or passwords. Log measurement
  *metadata* (e.g. "ingested 42 records for sync_job X") not the values.
- **Rate limiting**: applied especially to auth and AI coach endpoints
  to limit abuse and control LLM cost exposure.
- **Data export & deletion**: users can export their data and request
  account deletion; deletion cascades through owned tables or
  anonymizes per `DATABASE_DESIGN.md` §4.
- **Data minimization**: only request the HealthKit/Health Connect
  scopes actually used by current features; don't request broad
  permissions speculatively.

## 3. AI-specific constraints

- The LLM is never given direct database access. It receives only the
  structured output of specific, scoped analytics tool calls for the
  authenticated user.
- No tool call path can be parameterized by the client to target another
  user's `user_id`.
- Token usage is monitored per user/conversation to bound cost and catch
  abuse.
- Prompts and tool schemas are versioned so a bad prompt change can be
  identified and rolled back.

## 4. Product-level constraint: no medical claims

The product must not diagnose conditions, prescribe medical treatment,
or claim to detect disease. Recommendation and AI-coach copy must avoid
language that implies clinical authority. This is a product requirement
enforced through UX copy review and AI output validation, not just a
legal footnote — see `PRODUCT_REQUIREMENTS.md` §7.

## 5. Compliance posture (MVP)

No specific regulatory certification (e.g. HIPAA) is claimed for the
MVP. Baseline hygiene (encryption, consent, access control, deletion,
export) is implemented regardless, and should be revisited against the
actual target market's requirements (e.g. GDPR if operating in/serving
the EU) before a public launch — this is an open item, not a closed one;
see `IMPLEMENTATION_PLAN.md` open decisions.

## 6. Threat notes specific to this product

- A wearable data breach is more sensitive than a typical SaaS breach —
  it can reveal sleep/location-adjacent patterns and health status.
  Treat it accordingly in access control and logging decisions above.
- The AI coach is a prompt-injection surface if any future feature lets
  user-controlled text flow into tool-selection logic unsanitized — tool
  calls must be constrained to a fixed, server-defined set, not
  freeform.
