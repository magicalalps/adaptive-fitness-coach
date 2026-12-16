"""Seed SYNTHETIC demo data for local development and product demos.

This data is fabricated. It is not derived from any real wearable sync and
must never be presented as real user data (see docs/PRODUCT_REQUIREMENTS.md
§7 and CLAUDE.md "Working agreement"). Every account created here is flagged
`is_demo=True` so it can be filtered out of any real analytics later.

Usage:
    python -m scripts.seed_demo_data            # requires DEMO_MODE=true
    python -m scripts.seed_demo_data --force     # override the guard, e.g. for local testing
"""

import argparse
import sys

from app.auth.service import EmailAlreadyRegisteredError, register_user
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.fitness_goal import FitnessGoal

DEMO_PASSWORD = "demo-password-1"

DEMO_PERSONAS = [
    {
        "email": "demo.runner@example.com",
        "display_name": "Demo Runner",
        "goal": {
            "goal_type": "improve_running_time",
            "description": "Break 25 minutes for a 5K",
            "target_value": 25,
            "target_unit": "minutes",
        },
    },
    {
        "email": "demo.strength@example.com",
        "display_name": "Demo Strength Athlete",
        "goal": {
            "goal_type": "increase_strength_consistency",
            "description": "Train 3x/week consistently",
            "target_value": 3,
            "target_unit": "sessions/week",
        },
    },
    {
        "email": "demo.hybrid@example.com",
        "display_name": "Demo Hybrid Athlete",
        "goal": {
            "goal_type": "hybrid_fitness",
            "description": "Balance running and strength training",
            "target_value": None,
            "target_unit": None,
        },
    },
]


def seed(force: bool) -> None:
    if not settings.demo_mode and not force:
        print(
            "Refusing to seed demo data: DEMO_MODE is not enabled.\n"
            "Set DEMO_MODE=true in .env, or re-run with --force for local testing.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    print("=" * 70)
    print("SEEDING SYNTHETIC DEMO DATA — NOT REAL USER DATA")
    print("=" * 70)

    db = SessionLocal()
    try:
        for persona in DEMO_PERSONAS:
            try:
                user = register_user(db, persona["email"], DEMO_PASSWORD, is_demo=True)
            except EmailAlreadyRegisteredError:
                print(f"  skip  {persona['email']} (already seeded)")
                continue

            user.profile.display_name = persona["display_name"]
            db.add(user.profile)

            goal_data = persona["goal"]
            db.add(FitnessGoal(user_id=user.id, **goal_data))
            db.commit()
            print(f"  seeded {persona['email']} / goal: {goal_data['goal_type']}")
    finally:
        db.close()

    print("Done. Demo accounts share the password:", DEMO_PASSWORD)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="seed even if DEMO_MODE is not set")
    args = parser.parse_args()
    seed(force=args.force)
