from datetime import datetime, timezone

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.consent.schemas import ConsentUpdate
from app.core.exceptions import ForbiddenError


async def read_student_consent(db: AsyncIOMotorDatabase, student_id: ObjectId) -> dict:
    now = datetime.now(timezone.utc)
    await db.consents.update_one(
        {"student_id": student_id},
        {
            "$setOnInsert": {
                "student_id": student_id,
                "share_summary_with_parent": False,
                "share_with_university_support": False,
                "allow_referral_data_share": False,
                "allow_wellbeing_analysis": True,
                "parent_phone": None,
                "parent_name": None,
                "reviewed_at": None,
                "updated_at": now,
            }
        },
        upsert=True,
    )
    return await db.consents.find_one({"student_id": student_id})


async def update_student_consent(
    db: AsyncIOMotorDatabase, student_id: ObjectId, data: ConsentUpdate
) -> dict:
    student = await db.users.find_one({"_id": student_id}, {"is_fast_student": 1})
    current = await db.consents.find_one({"student_id": student_id})
    values = data.model_dump()
    if data.allow_wellbeing_analysis is None:
        values["allow_wellbeing_analysis"] = (current or {}).get("allow_wellbeing_analysis", True)
    if data.allow_hosted_chat is None:
        values["allow_hosted_chat"] = (current or {}).get("allow_hosted_chat", False)
    if not values["allow_wellbeing_analysis"]:
        values.update(share_summary_with_parent=False, share_with_university_support=False)
    if values["share_with_university_support"] and not (student or {}).get("is_fast_student", False):
        raise ForbiddenError(detail="Only FAST students can enable university psychologist alerts")
    if not values["share_summary_with_parent"]:
        values.update(parent_phone=None, parent_name=None)
    values["reviewed_at"] = datetime.now(timezone.utc)
    await db.consents.update_one(
        {"student_id": student_id},
        {"$set": {**values, "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    return await db.consents.find_one({"student_id": student_id})
