"""Add panel demo accounts and chat histories without resetting existing data."""

import argparse
import asyncio
import os
from datetime import datetime, timezone

from app.db.indexes import create_indexes
from app.db.mongodb import close_mongo_connection, connect_to_mongo, get_database
from scripts.seed_demo_data import (
    PANEL_COUNSELORS,
    PANEL_STUDENTS,
    _seed_named_panel_accounts,
    _seed_panel_appointments,
)

PANEL_EMAILS = [*PANEL_STUDENTS.values(), *PANEL_COUNSELORS]


async def seed() -> None:
    if os.getenv("ALLOW_DEMO_SEED", "").lower() != "true":
        raise SystemExit("Set ALLOW_DEMO_SEED=true before adding panel demo data.")

    await connect_to_mongo()
    db = get_database()
    try:
        await create_indexes(db)
        existing_panel = await db.users.find(
            {"email": {"$in": PANEL_EMAILS}},
            {"email": 1, "synthetic": 1, "_id": 0},
        ).to_list(length=len(PANEL_EMAILS))
        if existing_panel:
            if (
                len(existing_panel) == len(PANEL_EMAILS)
                and all(user.get("synthetic") is True for user in existing_panel)
            ):
                print("All panel demo accounts already exist; no changes made.")
                return
            raise SystemExit(
                "Panel account emails already exist or are only partially seeded. "
                "No data was changed; review those accounts before retrying."
            )

        base_users = await db.users.find(
            {"email": {"$in": ["parent@mindpulse.com", "bilal@mindpulse.com", "counselor@mindpulse.com"]}},
            {"email": 1, "role": 1, "synthetic": 1, "_id": 1},
        ).to_list(length=3)
        required = {user["email"]: user for user in base_users}
        for email, role in (
            ("parent@mindpulse.com", "parent"),
            ("bilal@mindpulse.com", "student"),
            ("counselor@mindpulse.com", "counselor"),
        ):
            user = required.get(email)
            if not user or user.get("synthetic") is not True or user.get("role") != role:
                raise SystemExit(
                    f"Required synthetic demo {role} account {email} is missing. "
                    "No data was changed."
                )

        counselor_profile = await db.counselors.find_one(
            {"user_id": required["counselor@mindpulse.com"]["_id"], "is_active": True},
            {"_id": 1},
        )
        bilal_consent = await db.consents.find_one(
            {"student_id": required["bilal@mindpulse.com"]["_id"]},
            {"allow_referral_data_share": 1},
        )
        if not counselor_profile or not (bilal_consent or {}).get("allow_referral_data_share"):
            raise SystemExit(
                "The existing demo counselor profile or Bilal referral consent is missing. "
                "No data was changed."
            )

        non_synthetic_count = await db.users.count_documents(
            {"synthetic": {"$ne": True}}
        )
        today = datetime.now(timezone.utc).date()
        await _seed_panel_appointments(
            db, required["bilal@mindpulse.com"]
        )
        await _seed_named_panel_accounts(db, today)
        print(
            f"Added {len(PANEL_EMAILS)} panel demo accounts and their synthetic "
            f"chat histories to database {db.name}; preserved existing data "
            f"({non_synthetic_count} non-demo accounts)."
        )
    finally:
        await close_mongo_connection()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.parse_args()
    asyncio.run(seed())


if __name__ == "__main__":
    main()
