"""Student controls, mutual parent linking, and durable privacy requests."""

import asyncio
import logging
import secrets
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from urllib.parse import urlencode

from bson import ObjectId
import httpx
from pymongo.errors import DuplicateKeyError

from app.auth.security import hash_password, verify_password
from app.core.config import settings
from app.core.exceptions import (
    NotFoundError,
    ServiceUnavailableError,
    ValidationFailedError,
)

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def digest(secret: str) -> str:
    return sha256(secret.encode("utf-8")).hexdigest()


def email_is_ready() -> bool:
    return bool(settings.email_api_key and settings.email_from and settings.public_app_url)


async def send_reset_email(recipient: str, token: str) -> None:
    query = urlencode({"token": token})
    reset_url = f"{settings.public_app_url.rstrip('/')}/#reset?{query}"
    text = (
        "A password reset was requested for your MindPulse account. "
        f"Open this link within 30 minutes to choose a new password:\n\n{reset_url}\n\n"
        "If you did not make this request, you can ignore this message."
    )
    async with httpx.AsyncClient(timeout=12) as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.email_api_key}"},
            json={
                "from": settings.email_from,
                "to": [recipient],
                "subject": "Reset your MindPulse password",
                "text": text,
            },
        )
        response.raise_for_status()


async def send_parent_invite_email(recipient: str, code: str) -> None:
    text = (
        "A MindPulse student invited you to view their shared well-being summary. "
        "This invitation does not share private chat messages.\n\n"
        f"Open MindPulse at {settings.public_app_url.rstrip('/')} and choose "
        "'Have an invite? Create a parent account'. Enter this email address and "
        f"invitation code: {code}\n\n"
        "If you already have a parent account, sign in and enter the code from "
        "the Parent dashboard. The invitation expires in 48 hours."
    )
    async with httpx.AsyncClient(timeout=12) as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.email_api_key}"},
            json={
                "from": settings.email_from,
                "to": [recipient],
                "subject": "Your MindPulse parent invitation",
                "text": text,
            },
        )
        response.raise_for_status()


async def request_password_reset(db, email: str) -> None:
    if not email_is_ready():
        return
    now = utc_now()
    token = secrets.token_urlsafe(32)
    user = await db.users.find_one_and_update(
        {
            "email": email.lower(),
            "is_active": True,
            "$or": [
                {"password_reset.requested_at": {"$exists": False}},
                {"password_reset.requested_at": {"$lt": now - timedelta(minutes=2)}},
            ],
        },
        {"$set": {"password_reset": {
            "digest": digest(token),
            "requested_at": now,
            "expires_at": now + timedelta(minutes=30),
        }}},
    )
    if user is not None:
        try:
            await send_reset_email(user["email"], token)
        except httpx.HTTPError:
            logger.warning("Password reset email delivery failed")
            await db.users.update_one(
                {"_id": user["_id"], "password_reset.digest": digest(token)},
                {"$unset": {"password_reset": ""}},
            )


async def confirm_password_reset(db, token: str, password: str) -> None:
    match = {"password_reset.digest": digest(token), "password_reset.expires_at": {"$gt": utc_now()}, "is_active": True}
    if await db.users.find_one(match, {"_id": 1}) is None:
        raise ValidationFailedError(detail="This reset link is invalid or expired")
    new_hash = await asyncio.to_thread(hash_password, password)
    result = await db.users.update_one(match, {
        "$set": {"password_hash": new_hash},
        "$unset": {"password_reset": ""},
        "$inc": {"auth_version": 1},
    })
    if result.modified_count != 1:
        raise ValidationFailedError(detail="This reset link is invalid or expired")


async def create_parent_invite(db, student_id: ObjectId, email: str) -> dict:
    if email_is_ready() is False and settings.environment == "production":
        raise ServiceUnavailableError(
            detail="Parent invitations are unavailable until email delivery is configured"
        )

    code = secrets.token_urlsafe(24)
    expires_at = utc_now() + timedelta(days=2)
    email = email.lower()
    await db.parent_invites.update_one(
        {"student_id": student_id, "parent_email": email.lower()},
        {"$set": {"digest": digest(code), "expires_at": expires_at}},
        upsert=True,
    )
    if email_is_ready():
        try:
            await send_parent_invite_email(email, code)
        except httpx.HTTPError as error:
            await db.parent_invites.delete_one(
                {"student_id": student_id, "digest": digest(code)}
            )
            logger.warning("Parent invitation email delivery failed")
            raise ServiceUnavailableError(
                detail="Could not send the parent invitation. Please try again."
            ) from error
        return {
            "message": "Invitation email sent. It expires in 48 hours.",
            "invite_code": None,
            "expires_at": expires_at,
        }

    return {
        "message": "Email is not configured in development. Share this code directly with the parent.",
        "invite_code": code,
        "expires_at": expires_at,
    }


async def register_parent_with_invite(
    db,
    code: str,
    email: str,
    password: str,
    full_name: str,
) -> dict:
    email = email.lower()
    lookup = {
        "digest": digest(code),
        "expires_at": {"$gt": utc_now()},
        "parent_email": email,
    }
    invite = await db.parent_invites.find_one(lookup)
    if invite is None:
        raise ValidationFailedError(
            detail="This invitation code is invalid or expired for this email"
        )

    student = await db.users.find_one(
        {"_id": invite["student_id"], "role": "student", "is_active": True},
        {"_id": 1},
    )
    if student is None:
        raise ValidationFailedError(
            detail="This invitation code is invalid or expired for this email"
        )

    existing = await db.users.find_one({"email": email}, {"_id": 1})
    if existing is not None:
        raise ValidationFailedError(
            detail="This email already has an account. Sign in as a parent and accept the invitation from the Parent dashboard."
        )

    parent = {
        "role": "parent",
        "email": email,
        "password_hash": hash_password(password),
        "full_name": full_name.strip(),
        "linked_student_ids": [invite["student_id"]],
        "created_at": utc_now(),
        "is_active": True,
    }
    try:
        result = await db.users.insert_one(parent)
    except DuplicateKeyError:
        raise ValidationFailedError(
            detail="This email already has an account. Sign in as a parent and accept the invitation from the Parent dashboard."
        ) from None

    await db.parent_invites.delete_one(lookup)
    parent["_id"] = result.inserted_id
    return parent


async def accept_parent_invite(db, parent: dict, code: str) -> None:
    lookup = {"digest": digest(code), "expires_at": {"$gt": utc_now()}, "parent_email": parent["email"].lower()}
    invite = await db.parent_invites.find_one(lookup)
    student_id = invite["student_id"] if invite else None
    if student_id is None or not await db.users.find_one({"_id": student_id, "role": "student", "is_active": True}):
        raise ValidationFailedError(detail="This invitation is invalid or expired for your account")
    await db.users.update_one({"_id": parent["_id"], "role": "parent"}, {"$addToSet": {"linked_student_ids": student_id}})
    await db.parent_invites.delete_one(lookup)


async def linked_parents(db, student_id: ObjectId) -> list[dict]:
    parents = db.users.find(
        {"role": "parent", "is_active": True, "linked_student_ids": student_id},
        {"email": 1, "full_name": 1},
    )
    return [
        {"parent_id": parent["_id"], "full_name": parent["full_name"], "email": parent["email"]}
        async for parent in parents
    ]


async def unlink_parent(db, student_id: ObjectId, parent_id: ObjectId) -> None:
    parent = await db.users.find_one({"_id": parent_id, "role": "parent", "linked_student_ids": student_id}, {"email": 1})
    if parent is None:
        raise NotFoundError(detail="Linked parent account not found")
    await db.parent_invites.delete_many({"student_id": student_id, "parent_email": parent["email"].lower()})
    await db.users.update_one({"_id": parent_id}, {"$pull": {"linked_student_ids": student_id}})


async def request_deletion(db, user: dict, password: str) -> dict:
    if len(password.encode("utf-8")) > 72 or not await asyncio.to_thread(verify_password, password, user["password_hash"]):
        raise ValidationFailedError(detail="Enter your current password to confirm deletion")
    receipt = secrets.token_urlsafe(24)
    now = utc_now()
    await db.privacy_deletions.insert_one({
        "student_id": user["_id"],
        "digest": digest(receipt),
        "status": "pending",
        "requested_at": now,
        "process_after": now + timedelta(minutes=2),
    })
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"is_active": False, "deletion_pending": True}})
    await db.consents.update_one({"student_id": user["_id"]}, {
        "$set": {
            "share_summary_with_parent": False,
            "share_with_university_support": False,
            "allow_referral_data_share": False,
            "allow_wellbeing_analysis": False,
            "allow_hosted_chat": False,
        },
    })
    return {"receipt": receipt, "status": "pending", "requested_at": now}


async def deletion_status(db, receipt: str) -> dict:
    item = await db.privacy_deletions.find_one(
        {"digest": digest(receipt)},
        {"status": 1, "requested_at": 1, "completed_at": 1},
    )
    if item is None:
        raise NotFoundError(detail="This deletion receipt was not found")
    return item


async def process_deletions(db) -> None:
    cursor = db.privacy_deletions.find({"status": "pending", "process_after": {"$lte": utc_now()}}).limit(20)
    async for item in cursor:
        student_id = item["student_id"]
        await db.users.update_one({"_id": student_id}, {"$set": {"is_active": False, "deletion_pending": True}})
        await db.users.update_many({"role": "parent", "linked_student_ids": student_id}, {"$pull": {"linked_student_ids": student_id}})
        await db.student_profiles.delete_many({"user_id": student_id})
        for collection in (
            "consents", "baselines", "behavioral_signals", "sentiment_results",
            "risk_scores", "chat_sessions", "messages", "appointments",
            "escalation_events", "alert_deliveries", "parent_invites", "push_subscriptions",
        ):
            await db[collection].delete_many({"student_id": student_id})
        await db.audit_logs.delete_many({"$or": [{"student_id": student_id}, {"actor_id": student_id}]})
        await db.users.delete_one({"_id": student_id, "deletion_pending": True})
        await db.privacy_deletions.update_one(
            {"_id": item["_id"]},
            {
                "$set": {"status": "complete", "completed_at": utc_now()},
                "$unset": {"student_id": "", "process_after": ""},
            },
        )


async def deletion_worker(db) -> None:
    while True:
        try:
            await process_deletions(db)
        except Exception:
            logger.exception("Privacy cleanup will retry")
        await asyncio.sleep(30)
