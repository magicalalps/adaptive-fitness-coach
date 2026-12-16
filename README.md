# Adaptive AI Fitness Coach

An iPhone app and backend that turn Apple Health data into a personal
picture of your fitness: what is normal *for you*, whether that is
changing, and how your training is going.

Every number comes from documented, tested formulas. When there isn't
enough data, the app says so instead of guessing.

## Status

| Milestone | Status |
|---|---|
| App foundation: accounts, goals, mobile app | Done |
| Apple Health sync | Done, tested on a real iPhone with Apple Watch data |
| Analytics: baselines, trends, workouts, running pace | Built and tested; final on-phone check pending |
| AI coaching: explanations and recommendations | **Planned, not started** |
| Android (Health Connect) | Planned, not started |

It runs locally for development. It isn't hosted or on the App Store.

## What works today

- **Accounts:** sign-up and login with short-lived JWT access tokens and
  rotating refresh tokens. Each user can only reach their own data.
- **Apple Health sync:** steps, distance, exercise minutes, sleep, heart
  rate, resting heart rate, HRV, VO₂ max and workouts, read-only.
- **Safe re-syncing:** repeated readings are skipped, daily totals are
  updated in place, impossible values are rejected one by one, and every
  sync is logged.
- **Personal baselines:** median and typical range over 28 days, with a
  confidence level based on how many days have data.
- **Trends:** the last 7 days compared with the 4 weeks before them.
- **Workouts and running:** weekly volume and typical pace, with
  duplicate recordings from two apps counted once.

## How it fits together

```
Apple Health -> iOS app (React Native) -> FastAPI -> PostgreSQL
                                             |
                                             +-> analytics (pure Python)
```

The planned AI coach will only explain figures the analytics code has
already calculated. It won't produce numbers of its own.

## Tech stack

- **Mobile:** React Native, TypeScript, Expo (development build), HealthKit
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, Alembic
- **Database:** PostgreSQL
- **Tooling:** Docker Compose, pytest

## Run it locally

Backend (needs Docker):

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec backend alembic upgrade head
```

The API is then at http://localhost:8000, with interactive docs at `/docs`.

iOS app (needs a Mac with Xcode; Expo Go can't load HealthKit):

```bash
cd apps/mobile
npm install
cp .env.example .env
npx expo run:ios
```

## Tests

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

146 backend tests cover login and security, data separation between
users, duplicate handling, time zones, and the analytics rules.

## Documentation

- [Project status](docs/PROJECT_STATUS.md): plain-language progress
- [Analytics methodology](docs/ANALYTICS_METHODOLOGY.md): every formula and threshold
- [System architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Database design](docs/DATABASE_DESIGN.md)
- [API specification](docs/API_SPECIFICATION.md)
- [Data dictionary](docs/DATA_DICTIONARY.md)
- [Security](docs/SECURITY.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Engineering log](docs/ENGINEERING_LOG.md)

Health figures shown in this repository are made-up samples. This project
is not a medical device and doesn't give medical advice.
