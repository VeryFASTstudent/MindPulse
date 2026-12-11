"""
Chat business logic.

Message flow (matches the blueprint's sequence diagram):
Student -> POST /chat/message -> this module ->
    1. get_or_create_active_session
    2. save the student's message
    3. build recent conversation history
    4. ai/llm_client.generate_chat_reply()
    5. save the assistant's reply
    6. return both messages

Signal extraction (turning this into sentiment_results / behavioral_signals)
is deliberately NOT done here -- that's Phase 6 (sentiment analysis) and
hooks in as an async step after save_message, without changing this flow.
"""

from datetime import datetime, timedelta, timezone
import re

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from ai.llm_client import generate_chat_reply, generate_intent_reply, summarize_chat_context
from app.chat.guardrails import classify_input, normalize_text
from app.behavior.schemas import CheckinRequest

# A session is considered "active" if the last message was within this
# window; otherwise a new session starts. This keeps chat_sessions
# meaningfully grouped by conversation rather than one giant session per
# student forever.
SESSION_IDLE_TIMEOUT = timedelta(hours=2)

# How many prior messages to send back to the LLM as context. Kept small
# on purpose -- enough for a coherent reply, not so much that every
# message balloons token usage/cost.
HISTORY_WINDOW = 8
SUMMARY_BATCH_SIZE = 24
SUMMARY_REFRESH_INTERVAL = 8
MAX_SUMMARY_BATCHES_PER_MESSAGE = 3
CHECKIN_ANSWER_PATTERN = re.compile(
    r"\d+(?:\.\d+)?(?:\s*(?:/\s*10|hours?|hrs?|h))?[.!]?",
    re.IGNORECASE,
)
CHECKIN_FIELDS = ("stress", "workload", "sleep_hours", "activity")
CHECKIN_PROMPTS = {
    "stress": "What is your stress level today from 1 to 10?",
    "workload": "What is your workload today from 1 to 10?",
    "sleep_hours": "How many hours did you sleep? You can use a number from 0 to 24.",
    "activity": "What is your activity level today from 0 to 10?",
}


def _checkin_number(text: str) -> float | None:
    match = re.fullmatch(
        r"(-?\d+(?:\.\d+)?)(?:\s*(?:/\s*10|hours?|hrs?|h))?[.!]?",
        normalize_text(text),
        flags=re.IGNORECASE,
    )
    return float(match.group(1)) if match else None


def _validate_checkin_value(field: str, value: float | None) -> bool:
    if value is None:
        return False
    if field in {"stress", "workload"}:
        return value.is_integer() and 1 <= value <= 10
    if field == "activity":
        return value.is_integer() and 0 <= value <= 10
    return 0 <= value <= 24


def _checkin_prompt(state: dict) -> str:
    return CHECKIN_PROMPTS[state["field"]]


async def _handle_checkin_message(db: AsyncIOMotorDatabase, session: dict, student_id: ObjectId, text: str) -> str | None:
    normalized = normalize_text(text).lower()
    draft = session.get("checkin_draft") or {}
    status = draft.get("status")
    if normalized in {"skip", "cancel", "cancel check-in", "stop", "no"} and status in {"collecting", "awaiting_confirmation"}:
        await db.chat_sessions.update_one(
            {"_id": session["_id"]}, {"$set": {"checkin_draft.status": "cancelled"}}
        )
        return "Your check-in draft was cancelled. You can start another one anytime."
    if status not in {"collecting", "awaiting_confirmation"}:
        if normalized in {"check in", "daily check-in", "start check-in", "checkin"}:
            draft = {"field": CHECKIN_FIELDS[0], "status": "collecting", "values": {}}
            await db.chat_sessions.update_one({"_id": session["_id"]}, {"$set": {"checkin_draft": draft}})
            return CHECKIN_PROMPTS[CHECKIN_FIELDS[0]]
        return None
    if draft.get("status") != "collecting":
        return None
    field = draft["field"]
    value = _checkin_number(text)
    if value is None:
        return None
    if not _validate_checkin_value(field, value):
        return f"That value is outside the allowed range. {_checkin_prompt(draft)}"
    draft["values"][field] = int(value) if value.is_integer() else value
    next_index = CHECKIN_FIELDS.index(field) + 1
    if next_index < len(CHECKIN_FIELDS):
        draft["field"] = CHECKIN_FIELDS[next_index]
        await db.chat_sessions.update_one({"_id": session["_id"]}, {"$set": {"checkin_draft": draft}})
        return CHECKIN_PROMPTS[draft["field"]]
    draft["status"] = "awaiting_confirmation"
    await db.chat_sessions.update_one({"_id": session["_id"]}, {"$set": {"checkin_draft": draft}})
    values = draft["values"]
    return (
        f"Here is your check-in: stress {values['stress']}/10, workload {values['workload']}/10, "
        f"sleep {values['sleep_hours']} hours, activity {values['activity']}/10. "
        "Please confirm it in the app, edit it, or cancel."
    )


async def get_or_create_active_session(db: AsyncIOMotorDatabase, student_id: ObjectId) -> dict:
    session = await db.chat_sessions.find_one({"student_id": student_id, "status": "active"})
    now = datetime.now(timezone.utc)

    if session:
        last = session["last_message_at"]
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if now - last < SESSION_IDLE_TIMEOUT:
            return session
        await db.chat_sessions.update_one({"_id": session["_id"]}, {"$set": {"status": "closed"}})

    new_session = {
        "student_id": student_id,
        "started_at": now,
        "last_message_at": now,
        "status": "active",
    }
    result = await db.chat_sessions.insert_one(new_session)
    new_session["_id"] = result.inserted_id
    return new_session


async def save_message(
    db: AsyncIOMotorDatabase,
    session_id: ObjectId,
    student_id: ObjectId,
    sender: str,
    text: str,
    response_mode: str | None = None,
) -> dict:
    doc = {
        "session_id": session_id,
        "student_id": student_id,
        "sender": sender,
        "text": text,
        "created_at": datetime.now(timezone.utc),
    }
    if response_mode is not None:
        doc["response_mode"] = response_mode
    result = await db.messages.insert_one(doc)
    doc["_id"] = result.inserted_id
    await db.chat_sessions.update_one(
        {"_id": session_id}, {"$set": {"last_message_at": doc["created_at"]}}
    )
    return doc


async def get_recent_history(db: AsyncIOMotorDatabase, session_id: ObjectId, limit: int = HISTORY_WINDOW) -> list[dict]:
    cursor = db.messages.find({"session_id": session_id}).sort("created_at", -1).limit(limit)
    docs = await cursor.to_list(length=limit)
    docs.reverse()  # oldest first, for correct conversational order
    return docs


def _older_than_boundary(boundary: dict) -> dict:
    created_at = boundary["created_at"]
    message_id = boundary["_id"]
    return {
        "$or": [
            {"created_at": {"$lt": created_at}},
            {"created_at": created_at, "_id": {"$lt": message_id}},
        ]
    }


def _newer_than_marker(marker: dict) -> dict:
    created_at = marker["created_at"]
    message_id = marker["message_id"]
    return {
        "$or": [
            {"created_at": {"$gt": created_at}},
            {"created_at": created_at, "_id": {"$gt": message_id}},
        ]
    }


def _safe_summary_messages(messages: list[dict]) -> list[dict[str, str]]:
    summary_messages = []
    excluded_modes = {"checkin", "safety", "blocked", "refused_out_of_scope"}
    for message in messages:
        text = message.get("text", "")
        if message.get("sender") == "student":
            if (
                CHECKIN_ANSWER_PATTERN.fullmatch(text.strip())
                or classify_input(text)[0] != "allowed"
            ):
                continue
            role = "user"
        elif message.get("sender") == "assistant":
            if message.get("response_mode") in excluded_modes:
                continue
            role = "assistant"
        else:
            continue
        summary_messages.append({"role": role, "content": text})
    return summary_messages


async def _refresh_context_summary(
    db: AsyncIOMotorDatabase,
    session: dict,
    recent_history: list[dict],
    *,
    allow_hosted: bool,
) -> tuple[str | None, list[dict[str, str]]]:
    summary = session.get("context_summary")
    if not allow_hosted or len(recent_history) < HISTORY_WINDOW:
        return summary, []

    boundary = recent_history[0]
    marker = session.get("context_summary_through")
    query = {
        "session_id": session["_id"],
        "$and": [_older_than_boundary(boundary)],
    }
    if marker:
        if (
            not isinstance(marker, dict)
            or not isinstance(marker.get("created_at"), datetime)
            or not isinstance(marker.get("message_id"), ObjectId)
        ):
            raise ValueError("Invalid chat context summary marker")
        query["$and"].append(_newer_than_marker(marker))

    for _ in range(MAX_SUMMARY_BATCHES_PER_MESSAGE):
        messages = db.messages.find(query).sort(
            [("created_at", 1), ("_id", 1)]
        ).limit(SUMMARY_BATCH_SIZE)
        pending = await messages.to_list(length=SUMMARY_BATCH_SIZE)
        if not pending:
            return summary, []
        if summary and len(pending) < SUMMARY_REFRESH_INTERVAL:
            return summary, _safe_summary_messages(pending)

        safe_messages = _safe_summary_messages(pending)
        updated_summary = summary
        if safe_messages:
            updated_summary = await summarize_chat_context(summary, safe_messages)
            if updated_summary is None:
                return summary, safe_messages

        marker = {
            "created_at": pending[-1]["created_at"],
            "message_id": pending[-1]["_id"],
        }
        updates = {"context_summary_through": marker}
        if updated_summary is not None:
            updates["context_summary"] = updated_summary
        await db.chat_sessions.update_one(
            {"_id": session["_id"]}, {"$set": updates}
        )
        session.update(updates)
        summary = updated_summary

        if len(pending) < SUMMARY_BATCH_SIZE:
            return summary, []
        query = {
            "session_id": session["_id"],
            "$and": [
                _older_than_boundary(boundary),
                _newer_than_marker(marker),
            ],
        }

    messages = db.messages.find(query).sort(
        [("created_at", 1), ("_id", 1)]
    ).limit(SUMMARY_BATCH_SIZE)
    pending = await messages.to_list(length=SUMMARY_BATCH_SIZE)
    return summary, _safe_summary_messages(pending)


async def handle_student_message(
    db: AsyncIOMotorDatabase, student_id: ObjectId, text: str
) -> tuple[dict, dict, str]:
    session = await get_or_create_active_session(db, student_id)
    student_message = await save_message(db, session["_id"], student_id, "student", text)

    input_mode, guarded_reply = classify_input(text)
    if guarded_reply is not None:
        assistant_message = await save_message(
            db, session["_id"], student_id, "assistant", guarded_reply, response_mode=input_mode
        )
        return student_message, assistant_message, input_mode

    checkin_reply = await _handle_checkin_message(db, session, student_id, text)
    if checkin_reply is not None:
        assistant_message = await save_message(
            db, session["_id"], student_id, "assistant", checkin_reply, response_mode="checkin"
        )
        return student_message, assistant_message, "checkin"

    history_docs = await get_recent_history(db, session["_id"])
    conversation = [
        {"role": "user" if m["sender"] == "student" else "assistant", "content": m["text"]}
        for m in history_docs
    ]

    consent = await db.consents.find_one({"student_id": student_id}, {"allow_hosted_chat": 1})
    allow_hosted = bool(consent and consent.get("allow_hosted_chat"))
    conversation_summary = None
    if (
        allow_hosted
        and conversation
        and generate_intent_reply(conversation[-1]["content"], include_topics=False) is None
    ):
        conversation_summary, older_context = await _refresh_context_summary(
            db, session, history_docs, allow_hosted=allow_hosted,
        )
        conversation = older_context + conversation
    reply_text, response_mode = await generate_chat_reply(
        conversation,
        allow_hosted=allow_hosted,
        conversation_summary=conversation_summary,
    )
    assistant_message = await save_message(
        db,
        session["_id"],
        student_id,
        "assistant",
        reply_text,
        response_mode=response_mode,
    )

    return student_message, assistant_message, response_mode
