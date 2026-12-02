import os
import unittest
from datetime import timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from bson import ObjectId

from app.account import service
from app.auth.security import hash_password, verify_password
from app.core.exceptions import ValidationFailedError
from app.db.mongodb import close_mongo_connection, connect_to_mongo, get_database


@unittest.skipUnless(os.getenv("MINDPULSE_TEST_DB") == "true", "Requires an isolated real MongoDB")
class AccountLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.assertEqual(os.environ.get("MONGO_DB_NAME"), "mindpulse_test")
        await connect_to_mongo()
        self.db = get_database()
        self.student_id, self.parent_id = ObjectId(), ObjectId()
        self.email = f"lifecycle-{uuid4().hex}@example.com"
        self.parent = {
            "_id": self.parent_id,
            "role": "parent",
            "email": f"parent-{self.email}",
            "is_active": True,
        }
        self.student = {
            "_id": self.student_id,
            "role": "student",
            "email": self.email,
            "is_active": True,
            "password_hash": hash_password("original-pass"),
        }
        await self.db.users.insert_many([self.student, self.parent])

    async def asyncTearDown(self):
        await self.db.users.delete_many({"_id": {"$in": [self.student_id, self.parent_id]}})
        await self.db.parent_invites.delete_many({"student_id": self.student_id})
        await self.db.messages.delete_many({"student_id": self.student_id})
        if hasattr(self, "receipt"):
            await self.db.privacy_deletions.delete_one({"digest": service.digest(self.receipt)})
        await close_mongo_connection()

    async def test_invite_binds_parent_and_cannot_be_reused(self):
        invite = await service.create_parent_invite(self.db, self.student_id, self.parent["email"])
        with self.assertRaises(ValidationFailedError):
            await service.accept_parent_invite(self.db, {**self.parent, "email": "other@example.com"}, invite["code"])
        await service.accept_parent_invite(self.db, self.parent, invite["code"])
        with self.assertRaises(ValidationFailedError):
            await service.accept_parent_invite(self.db, self.parent, invite["code"])
        parent = await self.db.users.find_one({"_id": self.parent_id})
        self.assertEqual(parent["linked_student_ids"], [self.student_id])
        await service.unlink_parent(self.db, self.student_id, self.parent_id)
        parent = await self.db.users.find_one({"_id": self.parent_id})
        self.assertEqual(parent["linked_student_ids"], [])

    async def test_reset_is_single_use_and_changes_token_version(self):
        with (
            patch.object(service, "email_is_ready", return_value=True),
            patch.object(service, "send_reset_email", new_callable=AsyncMock) as deliver,
        ):
            await service.request_password_reset(self.db, self.email)
            deliver.assert_awaited_once()
        recipient, token = deliver.await_args.args
        self.assertEqual(recipient, self.email)
        self.assertIsNone(await self.db.users.find_one({"password_reset.digest": token}))
        await service.confirm_password_reset(self.db, token, "new-password")
        with self.assertRaises(ValidationFailedError):
            await service.confirm_password_reset(self.db, token, "other-password")
        user = await self.db.users.find_one({"_id": self.student_id})
        self.assertEqual(user["auth_version"], 1)
        self.assertTrue(verify_password("new-password", user["password_hash"]))

    async def test_deletion_removes_records_and_keeps_anonymous_receipt(self):
        await self.db.messages.insert_one({"student_id": self.student_id, "text": "Test content"})
        with self.assertRaises(ValidationFailedError):
            await service.request_deletion(self.db, self.student, "wrong-password")
        result = await service.request_deletion(self.db, self.student, "original-pass")
        self.receipt = result["receipt"]
        self.assertEqual((await service.deletion_status(self.db, self.receipt))["status"], "pending")
        user = await self.db.users.find_one({"_id": self.student_id})
        self.assertFalse(user["is_active"])
        await self.db.privacy_deletions.update_one(
            {"digest": service.digest(self.receipt)},
            {"$set": {"process_after": service.utc_now() - timedelta(seconds=1)}},
        )
        await service.process_deletions(self.db)
        self.assertIsNone(await self.db.users.find_one({"_id": self.student_id}))
        self.assertIsNone(await self.db.messages.find_one({"student_id": self.student_id}))
        receipt = await self.db.privacy_deletions.find_one({"digest": service.digest(self.receipt)})
        self.assertEqual(receipt["status"], "complete")
        self.assertNotIn("student_id", receipt)
