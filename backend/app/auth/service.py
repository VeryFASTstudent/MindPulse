"""
Auth business logic: registration and login.

Registration also creates a `student_profiles` document when the role is
"student", matching the blueprint's collection relationship
(student_profiles.user_id -> users._id). Other roles don't get a profile
document in Phase 2 -- parent/counselor/admin-specific fields are added
alongside their respective dashboards in later phases.
"""

from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.auth.schemas import UserRegister, UserRole
from app.auth.security import hash_password, verify_password
from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError, ValidationFailedError


async def register_user(db: AsyncIOMotorDatabase, data: UserRegister) -> dict:
    if data.role is not UserRole.student:
        raise ForbiddenError(detail="Only student self-registration is permitted")

    email = data.email.lower()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise ValidationFailedError(detail="An account with this email already exists")

    university_domains = {
        item.strip().lower() for item in settings.university_email_domains.split(",") if item.strip()
    }
    is_fast_student = email.rsplit("@", 1)[-1] in university_domains
    if settings.require_university_email and not is_fast_student:
        raise ValidationFailedError(detail="Use an email address from an approved university domain")
    if settings.require_university_email and not (data.program or "").strip():
        raise ValidationFailedError(detail="Enter your program of study")
    user_doc = {
        "role": data.role.value,
        "email": email,
        "password_hash": hash_password(data.password),
        "full_name": data.full_name,
        "linked_student_ids": [],
        "created_at": datetime.now(timezone.utc),
        "is_active": True,
        "is_fast_student": is_fast_student,
    }
    try:
        result = await db.users.insert_one(user_doc)
    except DuplicateKeyError:
        raise ValidationFailedError(detail="An account with this email already exists") from None
    user_doc["_id"] = result.inserted_id

    if data.role.value == "student":
        await db.student_profiles.insert_one({
            "user_id": result.inserted_id,
            "university_id": data.university_id,
            "program": data.program,
            "semester": data.semester,
            "is_fast_student": is_fast_student,
            "created_at": datetime.now(timezone.utc),
        })
        await db.consents.update_one(
            {"student_id": result.inserted_id},
            {"$setOnInsert": {
                "allow_wellbeing_analysis": data.allow_wellbeing_analysis,
                "share_summary_with_parent": False,
                "share_with_university_support": False,
                "allow_referral_data_share": False,
                "reviewed_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
            }},
            upsert=True,
        )

    return user_doc


async def authenticate_user(db: AsyncIOMotorDatabase, email: str, password: str) -> dict:
    user = await db.users.find_one({"email": email.lower()})
    if user is None and email != email.lower():
        user = await db.users.find_one({"email": email})
    if not user or not verify_password(password, user["password_hash"]):
        raise UnauthorizedError(detail="Incorrect email or password")
    if not user.get("is_active", True):
        raise UnauthorizedError(detail="This account has been deactivated")
    return user
