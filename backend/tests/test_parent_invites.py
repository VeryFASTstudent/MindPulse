import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bson import ObjectId

from app.account import service
from app.core.exceptions import ValidationFailedError


class ParentInviteTests(unittest.IsolatedAsyncioTestCase):
    async def test_development_invite_returns_one_time_code(self):
        db = _Database()
        with patch.object(service, "email_is_ready", return_value=False):
            result = await service.create_parent_invite(
                db, ObjectId(), "Parent@Example.com"
            )

        self.assertTrue(result["invite_code"])
        self.assertIn("development", result["message"])
        self.assertNotIn("code", db.parent_invites.update_one.await_args.args[1]["$set"])
        self.assertEqual(
            db.parent_invites.update_one.await_args.args[0]["parent_email"],
            "parent@example.com",
        )

    async def test_email_invite_sends_code_without_returning_it(self):
        db = _Database()
        with (
            patch.object(service, "email_is_ready", return_value=True),
            patch.object(
                service, "send_parent_invite_email", new_callable=AsyncMock
            ) as send_email,
        ):
            result = await service.create_parent_invite(
                db, ObjectId(), "parent@example.com"
            )

        self.assertIsNone(result["invite_code"])
        self.assertIn("email sent", result["message"])
        sent_email, sent_code = send_email.await_args.args
        self.assertEqual(sent_email, "parent@example.com")
        self.assertEqual(len(sent_code), 32)

    async def test_registration_creates_parent_and_consumes_invite(self):
        student_id = ObjectId()
        parent_id = ObjectId()
        invite = {
            "student_id": student_id,
            "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
        }
        db = _Database(
            invite=invite,
            user_lookups=[{"_id": student_id}, None],
            inserted_id=parent_id,
        )

        parent = await service.register_parent_with_invite(
            db,
            "one-time-code",
            "Parent@Example.com",
            "parent-password",
            " Parent Example ",
        )

        inserted = db.users.insert_one.await_args.args[0]
        self.assertEqual(parent["role"], "parent")
        self.assertEqual(parent["email"], "parent@example.com")
        self.assertEqual(parent["full_name"], "Parent Example")
        self.assertEqual(parent["linked_student_ids"], [student_id])
        self.assertNotEqual(inserted["password_hash"], "parent-password")
        db.parent_invites.delete_one.assert_awaited_once()

    async def test_invalid_invite_does_not_create_account(self):
        db = _Database(invite=None)

        with self.assertRaises(ValidationFailedError):
            await service.register_parent_with_invite(
                db,
                "wrong-code",
                "parent@example.com",
                "parent-password",
                "Parent Example",
            )

        db.users.insert_one.assert_not_awaited()


class _Users:
    def __init__(self, lookups=None, inserted_id=None):
        self.find_one = AsyncMock(side_effect=lookups or [])
        self.insert_one = AsyncMock(
            return_value=SimpleNamespace(inserted_id=inserted_id or ObjectId())
        )


class _Invites:
    def __init__(self, invite=None):
        self.invite = invite
        self.update_one = AsyncMock()
        self.find_one = AsyncMock(return_value=invite)
        self.delete_one = AsyncMock()


class _Database:
    def __init__(self, invite=None, user_lookups=None, inserted_id=None):
        self.users = _Users(user_lookups, inserted_id)
        self.parent_invites = _Invites(invite)


if __name__ == "__main__":
    unittest.main()
