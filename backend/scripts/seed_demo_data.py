"""Seed guarded, synthetic MindPulse demo data.

Run from backend with ALLOW_DEMO_SEED=true:
    python -m scripts.seed_demo_data
    python -m scripts.seed_demo_data --reset
"""

import argparse
import asyncio
import json
import os
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from bson import ObjectId

from app.auth.security import hash_password
from app.auth.schemas import UserRegister, UserRole
from app.auth.service import register_user
from app.behavior.schemas import CheckinRequest
from app.behavior.service import submit_checkin
from app.baseline.service import build_baseline
from app.consent.schemas import ConsentUpdate
from app.consent.service import update_student_consent
from app.db.indexes import create_indexes
from app.db.mongodb import close_mongo_connection, connect_to_mongo, get_database
from app.referral.service import create_referral_request, set_counselor_slots
from app.risk_engine.service import get_risk_status
from app.chat.guardrails import CRISIS_PATTERN, normalize_text

PASSWORD = "Demo@12345"
DOMAIN = "@mindpulse.com"
DATA_PATH = Path(__file__).with_name("demo_chats.json")
STUDENT_EMAILS = [
    "aisha@mindpulse.com",
    "bilal@mindpulse.com",
    "hamza@mindpulse.com",
    "sana@mindpulse.com",
    "zainab@mindpulse.com",
]
ALL_EMAILS = STUDENT_EMAILS + [
    "parent@mindpulse.com",
    "counselor@mindpulse.com",
    "admin@mindpulse.com",
    "live@mindpulse.com",
]
PANEL_STUDENTS = {
    "Danyal": "mindpulse-panel-danyal@lhr.nu.edu.pk",
    "Nimra": "nimra.panel@example.com",
    "Hassan": "hassan.panel@example.com",
}
PANEL_COUNSELORS = {
    "counselor-academic@example.com": ("Academic Support Counselor (Demo)", "Exam stress and study routines"),
    "counselor-wellbeing@example.com": ("Student Well-being Counselor (Demo)", "Adjusting to university and everyday stress"),
}

CHECKINS: dict[str, list[dict[str, Any] | None]] = {
    "aisha@mindpulse.com": [
        {"self_rated_stress": 3, "workload": 4, "sleep_hours": 8, "activity_score": 6},
    ] * 10,
    # Boundary case: five baseline observations, two missed check-ins, and
    # three consecutive high observations. The existing engine decides.
    "bilal@mindpulse.com": (
        [{"self_rated_stress": 2, "workload": 2, "sleep_hours": 9, "activity_score": 7}] * 5
        + [None, None]
        + [{"self_rated_stress": 10, "workload": 10, "sleep_hours": 1, "activity_score": 1}] * 3
    ),
    "hamza@mindpulse.com": [
        {"self_rated_stress": 4, "workload": 4, "sleep_hours": 7, "activity_score": 5},
        {"self_rated_stress": 4, "workload": 4, "sleep_hours": 7, "activity_score": 5},
        {"self_rated_stress": 4, "workload": 5, "sleep_hours": 7, "activity_score": 5},
        {"self_rated_stress": 4, "workload": 4, "sleep_hours": 7, "activity_score": 5},
        {"self_rated_stress": 4, "workload": 4, "sleep_hours": 7, "activity_score": 5},
        {"self_rated_stress": 4, "workload": 4, "sleep_hours": 7, "activity_score": 5},
        {"self_rated_stress": 4, "workload": 4, "sleep_hours": 7, "activity_score": 5},
        {"self_rated_stress": 9, "workload": 9, "sleep_hours": 3, "activity_score": 1},
        {"self_rated_stress": 4, "workload": 4, "sleep_hours": 7, "activity_score": 5},
        {"self_rated_stress": 4, "workload": 4, "sleep_hours": 7, "activity_score": 5},
    ],
    "sana@mindpulse.com": [
        None,
        {"self_rated_stress": 5, "workload": 5, "sleep_hours": 7, "activity_score": 4},
        None,
        None,
        {"self_rated_stress": 5, "workload": 6, "sleep_hours": 6, "activity_score": 4},
        None,
        None,
        None,
        {"self_rated_stress": 6, "workload": 6, "sleep_hours": 6, "activity_score": 3},
        {"self_rated_stress": 5, "workload": 5, "sleep_hours": 7, "activity_score": 4},
    ],
    "zainab@mindpulse.com": [
        {"self_rated_stress": 7, "workload": 8, "sleep_hours": 6, "activity_score": 5},
    ] * 10,
}


def _load_chats() -> dict[str, Any]:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))["students"]


def _fixture_sentiment(email: str, index: int, target: float) -> float:
    """Controlled sentiment input for the sustained-high boundary scenario."""
    if email == "bilal@mindpulse.com":
        return 0.8 if index < 5 else target
    return target


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time.min)


def _account(email: str, role: str, name: str, **extra: Any) -> dict[str, Any]:
    return {
        "_id": ObjectId(),
        "role": role,
        "email": email,
        "password_hash": hash_password(PASSWORD),
        "full_name": name,
        "linked_student_ids": extra.pop("linked_student_ids", []),
        "created_at": datetime.now(timezone.utc),
        "is_active": True,
        "synthetic": True,
        **extra,
    }


async def _delete_demo_data(db: Any, *, panel: bool = False) -> None:
    emails = ALL_EMAILS + [*PANEL_STUDENTS.values(), *PANEL_COUNSELORS] if panel else ALL_EMAILS
    demo_users = await db.users.find(
        {"email": {"$in": emails}}, {"_id": 1}
    ).to_list(length=100)
    demo_ids = [user["_id"] for user in demo_users]
    await db.users.delete_many({"email": {"$in": emails}})
    for collection in (
        "student_profiles", "consents", "baselines", "behavioral_signals",
        "sentiment_results", "risk_scores", "chat_sessions", "messages",
        "escalation_events", "alert_deliveries", "appointments", "audit_logs", "counselors",
    ):
        filters = [{"synthetic": True}]
        if demo_ids:
            if collection in {"student_profiles", "counselors"}:
                filters.append({"user_id": {"$in": demo_ids}})
            elif collection in {
                "consents", "baselines", "behavioral_signals", "sentiment_results",
                "risk_scores", "chat_sessions", "messages", "escalation_events",
                "alert_deliveries", "appointments",
            }:
                filters.append({"student_id": {"$in": demo_ids}})
        await db[collection].delete_many({"$or": filters})


async def _seed_accounts(db: Any) -> dict[str, dict[str, Any]]:
    students: dict[str, dict[str, Any]] = {}
    for email in STUDENT_EMAILS:
        name = email.split("@", 1)[0].title()
        user = _account(email, "student", name, is_fast_student=True)
        await db.users.insert_one(user)
        students[email] = user
        await db.student_profiles.insert_one({
            "user_id": user["_id"], "university_id": "DEMO", "program": "Synthetic Study",
            "semester": 5, "created_at": datetime.now(timezone.utc), "synthetic": True,
        })
        await db.consents.insert_one({
            "student_id": user["_id"], "share_summary_with_parent": email == "bilal@mindpulse.com",
            "share_with_university_support": True,
            "allow_referral_data_share": email == "bilal@mindpulse.com",
            "updated_at": datetime.now(timezone.utc), "synthetic": True,
        })
    bilal_id = students["bilal@mindpulse.com"]["_id"]
    parent = _account("parent@mindpulse.com", "parent", "Demo Parent", linked_student_ids=[bilal_id])
    counselor = _account("counselor@mindpulse.com", "counselor", "Demo Counselor")
    admin = _account("admin@mindpulse.com", "admin", "Demo Admin")
    live = _account("live@mindpulse.com", "student", "Live Demo Student", is_fast_student=True)
    await db.users.insert_many([parent, counselor, admin, live])
    await db.student_profiles.insert_one({"user_id": live["_id"], "university_id": "DEMO", "program": "Live Demo", "semester": 1, "created_at": datetime.now(timezone.utc), "synthetic": True})
    await db.consents.insert_one({"student_id": live["_id"], "share_summary_with_parent": True, "share_with_university_support": True, "allow_referral_data_share": True, "updated_at": datetime.now(timezone.utc), "synthetic": True})
    await db.counselors.insert_one({"user_id": counselor["_id"], "full_name": counselor["full_name"], "specialization": "Student well-being", "contact_email": counselor["email"], "availability": "Demo hours", "is_active": True, "synthetic": True})
    return students


async def _seed_student(db: Any, email: str, user: dict[str, Any], chats: dict[str, Any], today: date) -> None:
    days = chats[email]["days"]
    targets = chats[email]["sentiments"]
    checkins = CHECKINS[email]
    sentiment_index = 0
    for index, scripted in enumerate(days):
        day = today - timedelta(days=9 - index)
        start = _day_start(day)
        count = len(scripted) // 2
        if count:
            target = _fixture_sentiment(email, index, targets[sentiment_index])
            sentiment_index += 1
            session_id = ObjectId()
            await db.chat_sessions.insert_one({"_id": session_id, "student_id": user["_id"], "started_at": start, "last_message_at": start, "status": "closed", "synthetic": True})
            for message_index, text in enumerate(scripted):
                message_result = await db.messages.insert_one({"session_id": session_id, "student_id": user["_id"], "sender": "student" if message_index % 2 == 0 else "assistant", "text": text, "created_at": start + timedelta(hours=14, minutes=message_index * 3), "response_mode": "guided" if message_index % 2 else None, "synthetic": True})
                if message_index % 2 == 0:
                    if CRISIS_PATTERN.search(normalize_text(text)):
                        raise ValueError(f"Crisis phrase in demo corpus: {email} day {index + 1}")
                    await db.sentiment_results.insert_one({"message_id": message_result.inserted_id, "student_id": user["_id"], "date": start, "sentiment_score": target, "dominant_emotion": "joy" if target > 0.2 else "sadness" if target < -0.2 else "neutral", "confidence": 0.9, "synthetic": True})
        row = checkins[index]
        if row is not None:
            data = CheckinRequest(**row)
            saved = await submit_checkin(db, user["_id"], data, as_of=start)
            daily_scores = [
                result["sentiment_score"]
                async for result in db.sentiment_results.find(
                    {"student_id": user["_id"], "date": start},
                    {"sentiment_score": 1},
                )
            ]
            await db.behavioral_signals.update_one(
                {"_id": saved["_id"]},
                {"$set": {
                    "chat_messages_count": count,
                    "avg_sentiment": (
                        sum(daily_scores) / len(daily_scores) if daily_scores else None
                    ),
                    "synthetic": True,
                }},
            )
        elif count:
            daily_scores = [
                result["sentiment_score"]
                async for result in db.sentiment_results.find(
                    {"student_id": user["_id"], "date": start},
                    {"sentiment_score": 1},
                )
            ]
            await db.behavioral_signals.update_one(
                {"student_id": user["_id"], "date": start},
                {"$set": {
                    "chat_messages_count": count,
                    "avg_sentiment": (
                        sum(daily_scores) / len(daily_scores) if daily_scores else None
                    ),
                    "synthetic": True,
                }, "$setOnInsert": {
                    "student_id": user["_id"], "date": start, "checkin_completed": False,
                }},
                upsert=True,
            )


async def _seed_panel_appointments(db: Any, student: dict[str, Any]) -> None:
    counselor = await db.users.find_one({"email": "counselor@mindpulse.com", "synthetic": True})
    profile = await db.counselors.find_one({"user_id": counselor["_id"]})
    tomorrow = (_day_start(datetime.now(timezone.utc).date()) + timedelta(days=1)).replace(tzinfo=timezone.utc)
    slots = [tomorrow + timedelta(hours=hour) for hour in (8, 9, 10)]
    await db.counselors.update_one(
        {"user_id": counselor["_id"], "is_active": True},
        {"$addToSet": {"slots": {"$each": slots}}},
    )
    request = await create_referral_request(
        db, student, profile["_id"], student_confirmed=True, slot_start=slots[0],
    )
    await db.appointments.update_one({"_id": request["_id"]}, {"$set": {"synthetic": True}})


async def _seed_named_panel_accounts(db: Any, today: date) -> None:
    transcript = json.loads(Path(__file__).with_name("panel_demo_chats.json").read_text(encoding="utf-8"))
    for name, email in PANEL_STUDENTS.items():
        danyal = name == "Danyal"
        student = await register_user(db, UserRegister(
            email=email, password=PASSWORD, full_name=name, role=UserRole.student,
            program="Computer Science", semester=5, allow_wellbeing_analysis=True,
        ))
        student_id = student["_id"]
        await db.users.update_one({"_id": student_id}, {"$set": {"synthetic": True}})
        await db.student_profiles.update_one({"user_id": student_id}, {"$set": {"synthetic": True}})
        await update_student_consent(db, student_id, ConsentUpdate(
            share_summary_with_parent=danyal,
            share_with_university_support=danyal,
            allow_referral_data_share=True,
        ))
        if danyal:
            await db.users.update_one(
                {"email": "parent@mindpulse.com", "synthetic": True},
                {"$addToSet": {"linked_student_ids": student_id}},
            )

        conversations = transcript[name]
        for index, (message, reply) in enumerate(conversations):
            day = _day_start(today - timedelta(days=len(conversations) - index))
            session_id = ObjectId()
            started = day + timedelta(hours=14)
            replied = started + timedelta(minutes=2)
            await db.chat_sessions.insert_one({
                "_id": session_id, "student_id": student_id, "started_at": started,
                "last_message_at": replied, "status": "closed", "synthetic": True,
            })
            await db.messages.insert_many([
                {"session_id": session_id, "student_id": student_id, "sender": "student",
                 "text": message, "created_at": started, "synthetic": True},
                {"session_id": session_id, "student_id": student_id, "sender": "assistant",
                 "text": reply, "created_at": replied, "response_mode": "guided", "synthetic": True},
            ])
            signal = await submit_checkin(db, student_id, CheckinRequest(
                self_rated_stress=4 + index % 3, workload=5 + index % 3,
                sleep_hours=7 - index % 3 * 0.5, activity_score=5 + index % 2,
            ), as_of=day)
            await db.behavioral_signals.update_one(
                {"_id": signal["_id"]}, {"$set": {"synthetic": True, "chat_messages_count": 1}},
            )

    tomorrow = (_day_start(today) + timedelta(days=1)).replace(tzinfo=timezone.utc)
    for index, (email, (name, specialization)) in enumerate(PANEL_COUNSELORS.items()):
        counselor = _account(email, "counselor", name)
        await db.users.insert_one(counselor)
        await db.counselors.insert_one({
            "user_id": counselor["_id"], "full_name": name, "specialization": specialization,
            "contact_email": email, "availability": "Demo appointment times", "is_active": True,
            "synthetic": True,
        })
        await set_counselor_slots(
            db, counselor["_id"], [tomorrow + timedelta(hours=11 + index)],
        )


async def seed(reset: bool, *, panel: bool = False) -> None:
    if os.getenv("ALLOW_DEMO_SEED", "").lower() != "true":
        raise SystemExit("Refusing demo seed: set ALLOW_DEMO_SEED=true explicitly.")
    await connect_to_mongo()
    db = get_database()
    try:
        if panel and (
            db.name != "mindpulse_panel"
            or await db.users.find_one({"synthetic": {"$ne": True}}, {"_id": 1})
        ):
            raise SystemExit("Panel fixtures require the dedicated mindpulse_panel database with no real accounts.")
        await create_indexes(db)
        conflicts = await db.users.find(
            {"email": {"$in": ALL_EMAILS}, "synthetic": {"$ne": True}},
            {"email": 1},
        ).to_list(length=100)
        if conflicts:
            emails = ", ".join(item["email"] for item in conflicts)
            raise SystemExit(f"Refusing to mix demo data with real accounts: {emails}")
        existing_demo = await db.users.find_one({"email": {"$in": ALL_EMAILS}, "synthetic": True})
        if reset or existing_demo is not None:
            await _delete_demo_data(db, panel=panel)
        students = await _seed_accounts(db)
        chats = _load_chats()
        today = datetime.now(timezone.utc).date()
        for email, user in students.items():
            await _seed_student(db, email, user, chats, today)
        results = {}
        for email, user in students.items():
            for index in range(10):
                result = await get_risk_status(db, user["_id"], as_of=today - timedelta(days=9 - index))
                if result["risk_level"] == "INSUFFICIENT_DATA":
                    await db.risk_scores.update_one({"student_id": user["_id"], "date": _day_start(today - timedelta(days=9 - index))}, {"$set": {"risk_level": result["risk_level"], "student_id": user["_id"], "date": _day_start(today - timedelta(days=9 - index)), "synthetic": True}}, upsert=True)
            latest = await get_risk_status(db, user["_id"], as_of=today)
            results[email] = latest
        student_ids = [user["_id"] for user in students.values()]
        await db.baselines.update_many(
            {"student_id": {"$in": student_ids}}, {"$set": {"synthetic": True}}
        )
        await db.risk_scores.update_many(
            {"student_id": {"$in": student_ids}}, {"$set": {"synthetic": True}}
        )
        bilal = students["bilal@mindpulse.com"]
        if panel:
            await _seed_panel_appointments(db, bilal)
            await _seed_named_panel_accounts(db, today)
        bilal_result = results["bilal@mindpulse.com"]
        if bilal_result["risk_level"] == "HIGH" and bilal_result["consecutive_days_at_level"] >= 3:
            await db.escalation_events.update_many(
                {"student_id": bilal["_id"]}, {"$set": {"synthetic": True}}
            )
            await db.audit_logs.update_many(
                {"student_id": bilal["_id"]}, {"$set": {"synthetic": True}}
            )
        print("role\temail\tpassword\tresult")
        for email in STUDENT_EMAILS:
            result = results[email]
            print(f"student\t{email}\t{PASSWORD}\t{result['risk_level']} / alert={'yes' if result.get('escalation_sent') else 'no'}")
        print(f"parent\tparent@mindpulse.com\t{PASSWORD}\tlinked to Bilal only")
        print(f"counselor\tcounselor@mindpulse.com\t{PASSWORD}\tdemo counselor profile")
        print(f"admin\tadmin@mindpulse.com\t{PASSWORD}\taggregate dashboard")
        print(f"student\tlive@mindpulse.com\t{PASSWORD}\tempty live-demo account")
        if panel:
            for name, email in PANEL_STUDENTS.items():
                share_note = "university sharing enabled" if name == "Danyal" else "demo chat history"
                print(f"student\t{email}\t{PASSWORD}\t{name}, {share_note}")
            for email, (name, _) in PANEL_COUNSELORS.items():
                print(f"counselor\t{email}\t{PASSWORD}\t{name}")
        for email, result in results.items():
            if email == "bilal@mindpulse.com" and result["risk_level"] != "HIGH":
                print(f"WARNING: Bilal actual result was {result}; adjust persona values, not the engine.")
            if email == "hamza@mindpulse.com" and result.get("escalation_sent"):
                print(f"WARNING: Hamza unexpectedly escalated: {result}; adjust persona values, not the engine.")
            if email == "zainab@mindpulse.com" and result["risk_level"] == "HIGH":
                print(f"WARNING: Zainab actual result was HIGH: {result}; adjust persona values, not the engine.")
    finally:
        await close_mongo_connection()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="delete synthetic demo data before recreating it")
    parser.add_argument("--panel", action="store_true", help="add evaluator appointment scenarios in mindpulse_panel")
    args = parser.parse_args()
    asyncio.run(seed(args.reset, panel=args.panel))


if __name__ == "__main__":
    main()
