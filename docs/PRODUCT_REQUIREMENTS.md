# Product Requirements Document — Adaptive AI Fitness Coach

Status: Draft (Milestone 0)
Last updated: 2026-11-12

## 1. Vision

An adaptive AI fitness coach that connects wearable data, understands an
individual's fitness goals, analyses training and recovery patterns, and
adapts recommendations based on observed progress.

Promise: "Understand your body. Train smarter. Improve continuously."

This is not a wearable analytics dashboard. The differentiator is a
closed-loop recommendation → outcome → refinement engine, not charts.

## 2. Target users (initial)

- Recreational runners
- Strength-training enthusiasts
- Hybrid fitness enthusiasts

All are regular smartwatch / fitness-band / fitness-app users. The
architecture must support additional sports later without a rewrite, but
the MVP does not build sport-specific features beyond these three.

## 3. Product principles (non-negotiable)

1. Wearable-first, minimal manual logging.
2. Device-independent architecture — no hard dependency on one wearable
   brand.
3. Personal baselines over population averages.
4. Goal-oriented coaching, not generic metrics.
5. Evidence-based and explainable recommendations — every suggestion must
   trace to specific measurements.
6. Continuous progress evaluation — recommendations are tracked and
   evaluated against subsequent outcomes.
7. Privacy and security by design.
8. No unsupported medical or health claims — no diagnosis, no disease
   detection, no treatment prescription.

## 4. Core user journey

1. Onboard, set a fitness goal (e.g. improve 5K time, build strength,
   general hybrid fitness).
2. Connect a wearable (Apple Health or Android Health Connect at MVP).
3. System establishes a personal baseline once sufficient history exists.
4. System surfaces trends and a conservative, explainable recommendation.
5. User acts (or doesn't); system observes subsequent measurements.
6. System evaluates whether the expected outcome occurred and uses that to
   refine future recommendations.
7. User can ask the AI coach grounded questions about their own data at
   any point.

## 5. MVP scope

In scope:
- Apple HealthKit and Android Health Connect ingestion.
- Activity, cardiovascular, sleep, running, and recovery metrics.
- Personal baseline engine with confidence/coverage indicators.
- Deterministic, rule-based recommendation engine (no ML model training).
- Recommendation outcome tracking and evaluation.
- Tool-grounded AI coach (LLM never invents measurements).
- Mobile app (React Native) covering the screens in
  `SYSTEM_ARCHITECTURE.md`.

Out of scope for MVP (explicitly deferred):
- Garmin, WHOOP, Oura, Fitbit, Strava integrations.
- Reinforcement learning / custom-trained personalization models.
- Strength-training exercise-level prescription beyond conservative
  volume/frequency guidance.
- Multi-device conflict resolution across more than two sources.
- Kafka/Kubernetes/microservices infrastructure.

## 6. Success criteria for the MVP

- A real user can connect one wearable, see their own data (not demo
  data) reflected accurately within the app, with correct units and
  timestamps.
- The baseline engine refuses to produce confident conclusions when data
  coverage is insufficient (this is a feature, not a bug).
- At least one full recommendation → observation → evaluation cycle can
  be demonstrated end-to-end with real or realistic data.
- The AI coach answers grounded questions using only the user's own data,
  via tool calls, and never fabricates a number.
- No critical security gaps: user data isolation, encrypted secrets, no
  sensitive data in logs.

## 7. Explicit constraints

- The product must not claim correlation is causation when evaluating
  recommendation outcomes.
- The product must not autonomously prescribe high-intensity training.
- Mock/demo/synthetic data must be clearly labelled and only used in an
  explicitly labelled demo environment — never presented as real user
  data.
