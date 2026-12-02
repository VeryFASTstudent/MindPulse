"""Best-effort, opt-in browser reminders with no well-being data in messages."""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pywebpush import WebPushException, webpush

from app.core.config import settings
from app.core.exceptions import ValidationFailedError

logger = logging.getLogger(__name__)


def configured() -> bool:
    return bool(settings.vapid_private_key and settings.vapid_public_key and settings.vapid_subject)


def validate(endpoint: str, timezone_name: str) -> None:
    try:
        url = urlsplit(endpoint)
        host = url.hostname or ""
        trusted_host = (
            host in {"fcm.googleapis.com", "updates.push.services.mozilla.com"}
            or host.endswith(".push.apple.com")
            or host.endswith(".notify.windows.com")
        )
        if url.scheme != "https" or url.port not in {None, 443} or not trusted_host or url.username or url.password:
            raise ValueError("Unrecognized push destination")
        ZoneInfo(timezone_name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ValidationFailedError(detail="This browser or time zone could not be registered for push") from error


def deliver(subscription: dict) -> None:
    webpush(
        subscription_info={"endpoint": subscription["endpoint"], "keys": subscription["keys"]},
        data=json.dumps({"title": "MindPulse check-in", "body": "Take a moment for your daily check-in."}),
        vapid_private_key=settings.vapid_private_key,
        vapid_claims={"sub": settings.vapid_subject},
        ttl=3600,
        timeout=8,
    )


async def dispatch_reminders(db) -> None:
    if not configured():
        return
    now = datetime.now(timezone.utc)
    cursor = db.push_subscriptions.find({"last_attempt": {"$not": {"$gte": now - timedelta(hours=22)}}})
    async for subscription in cursor:
        local_time = now.astimezone(ZoneInfo(subscription["timezone"]))
        profile = await db.student_profiles.find_one({"user_id": subscription["student_id"]}, {"reminder_time": 1})
        reminder_time = (profile or {}).get("reminder_time")
        if not reminder_time:
            continue
        hour, minute = map(int, reminder_time.split(":"))
        planned = local_time.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if not timedelta(0) <= local_time - planned < timedelta(minutes=20):
            continue
        user = await db.users.find_one({"_id": subscription["student_id"], "is_active": True}, {"_id": 1})
        if not user:
            continue
        claimed = await db.push_subscriptions.update_one(
            {"_id": subscription["_id"], "last_attempt": {"$not": {"$gte": now - timedelta(hours=22)}}},
            {"$set": {"last_attempt": now}},
        )
        if not claimed.modified_count:
            continue
        try:
            await asyncio.to_thread(deliver, subscription)
        except WebPushException as error:
            if error.response is not None and error.response.status_code in (404, 410):
                await db.push_subscriptions.delete_one({"_id": subscription["_id"]})
            else:
                logger.warning("Daily push reminder delivery failed")


async def reminder_worker(db) -> None:
    while True:
        try:
            await dispatch_reminders(db)
        except Exception:
            logger.exception("Reminder dispatch will retry")
        await asyncio.sleep(60)
