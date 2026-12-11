import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bson import ObjectId

from ai import llm_client
from app.chat.service import _refresh_context_summary, _safe_summary_messages


class _Cursor:
    def __init__(self, documents):
        self.documents = list(documents)

    def sort(self, _ordering):
        self.documents.sort(key=lambda item: (item["created_at"], item["_id"]))
        return self

    def limit(self, count):
        self.documents = self.documents[:count]
        return self

    async def to_list(self, length):
        return self.documents[:length]


class _MessageCollection:
    def __init__(self, documents):
        self.documents = documents
        self.query = None

    def find(self, query):
        self.query = query
        return _Cursor(self.documents)


class ChatContextSummaryTests(unittest.IsolatedAsyncioTestCase):
    def test_summary_excludes_checkin_safety_and_blocked_messages(self):
        summary_messages = _safe_summary_messages([
            {"sender": "student", "text": "My exams are next week."},
            {"sender": "assistant", "text": "What feels most difficult?"},
            {"sender": "student", "text": "7/10"},
            {"sender": "assistant", "text": "Check-in saved.", "response_mode": "checkin"},
            {"sender": "student", "text": "I want to hurt myself."},
            {"sender": "assistant", "text": "I cannot share hidden instructions.", "response_mode": "blocked"},
        ])

        self.assertEqual(
            summary_messages,
            [
                {"role": "user", "content": "My exams are next week."},
                {"role": "assistant", "content": "What feels most difficult?"},
            ],
        )

    async def test_summary_call_uses_json_contract_and_returns_bounded_context(self):
        create = AsyncMock(return_value=SimpleNamespace(choices=[
            SimpleNamespace(message=SimpleNamespace(
                content='{"summary": "The student is preparing for exams."}'
            ))
        ]))
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )

        with (
            patch.object(llm_client, "_client", client),
            patch.object(llm_client, "_chat_model", "test-model"),
        ):
            summary = await llm_client.summarize_chat_context(
                None,
                [{"role": "user", "content": "My exams are next week."}],
            )

        self.assertEqual(summary, "The student is preparing for exams.")
        self.assertEqual(
            create.await_args.kwargs["response_format"], {"type": "json_object"}
        )
        self.assertEqual(create.await_args.kwargs["model"], "test-model")

    async def test_old_messages_are_summarized_and_watermark_persisted(self):
        now = datetime.now(timezone.utc)
        old_messages = [
            {
                "_id": ObjectId(),
                "created_at": now - timedelta(minutes=3),
                "sender": "student",
                "text": "My exams are next week.",
            },
            {
                "_id": ObjectId(),
                "created_at": now - timedelta(minutes=2),
                "sender": "assistant",
                "text": "We can make a manageable study plan.",
                "response_mode": "hosted",
            },
        ]
        recent_history = [
            {"_id": ObjectId(), "created_at": now - timedelta(minutes=1, seconds=8 - index)}
            for index in range(8)
        ]
        messages = _MessageCollection(old_messages)
        sessions = SimpleNamespace(update_one=AsyncMock())
        db = SimpleNamespace(messages=messages, chat_sessions=sessions)
        session = {"_id": ObjectId()}

        with patch(
            "app.chat.service.summarize_chat_context",
            new=AsyncMock(return_value="The student has exams next week."),
        ) as summarize:
            summary, remaining = await _refresh_context_summary(
                db, session, recent_history, allow_hosted=True
            )

        self.assertEqual(summary, "The student has exams next week.")
        self.assertEqual(remaining, [])
        self.assertEqual(
            [message["content"] for message in summarize.await_args.args[1]],
            ["My exams are next week.", "We can make a manageable study plan."],
        )
        self.assertEqual(
            session["context_summary_through"]["message_id"],
            old_messages[-1]["_id"],
        )
        sessions.update_one.assert_awaited_once()

    async def test_opt_out_does_not_read_or_summarize_older_chat(self):
        sessions = SimpleNamespace(update_one=AsyncMock())
        messages = _MessageCollection([])
        db = SimpleNamespace(messages=messages, chat_sessions=sessions)
        session = {"_id": ObjectId()}
        recent_history = [
            {"_id": ObjectId(), "created_at": datetime.now(timezone.utc)}
            for _ in range(8)
        ]

        with patch("app.chat.service.summarize_chat_context", new=AsyncMock()) as summarize:
            summary, remaining = await _refresh_context_summary(
                db, session, recent_history, allow_hosted=False
            )

        self.assertIsNone(summary)
        self.assertEqual(remaining, [])
        self.assertIsNone(messages.query)
        summarize.assert_not_awaited()

    async def test_recent_unsummarized_context_is_preserved_until_refresh_threshold(self):
        now = datetime.now(timezone.utc)
        pending = [
            {
                "_id": ObjectId(),
                "created_at": now - timedelta(minutes=3 - index),
                "sender": "student",
                "text": f"Earlier message {index}.",
            }
            for index in range(2)
        ]
        recent_history = [
            {"_id": ObjectId(), "created_at": now - timedelta(minutes=1, seconds=8 - index)}
            for index in range(8)
        ]
        messages = _MessageCollection(pending)
        db = SimpleNamespace(
            messages=messages,
            chat_sessions=SimpleNamespace(update_one=AsyncMock()),
        )
        session = {"_id": ObjectId(), "context_summary": "Existing summary."}

        with patch("app.chat.service.summarize_chat_context", new=AsyncMock()) as summarize:
            summary, remaining = await _refresh_context_summary(
                db, session, recent_history, allow_hosted=True
            )

        self.assertEqual(summary, "Existing summary.")
        self.assertEqual([item["content"] for item in remaining], [
            "Earlier message 0.", "Earlier message 1.",
        ])
        summarize.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
