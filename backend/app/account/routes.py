from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, Response

from app.account import reminders, service
from app.account.schemas import (
    DeletionReceipt, DeletionReceiptRequest, DeletionRequest, InviteAccept,
    InviteRequest, InviteResult, LinkedParent, ParentInviteRegistration,
    ResetConfirmation, ResetRequest, PushSubscription, StudentProfile,
)
from app.auth.dependencies import require_role
from app.auth.schemas import Token
from app.auth.security import create_access_token, create_refresh_token
from app.core.exceptions import NotFoundError, ServiceUnavailableError
from app.db.mongodb import get_database

router = APIRouter()
student_only = require_role(["student"])
parent_only = require_role(["parent"])


@router.get("/profile", response_model=StudentProfile)
async def profile(user: dict = Depends(student_only), db=Depends(get_database)):
    return await db.student_profiles.find_one({"user_id": user["_id"]}) or {}


@router.put("/profile", response_model=StudentProfile)
async def update_profile(data: StudentProfile, user: dict = Depends(student_only), db=Depends(get_database)):
    await db.student_profiles.update_one({"user_id": user["_id"]}, {"$set": data.model_dump()}, upsert=True)
    return data


@router.put("/reminders", status_code=204)
async def subscribe(data: PushSubscription, user: dict = Depends(student_only), db=Depends(get_database)):
    if not reminders.configured():
        raise ServiceUnavailableError(detail="Browser push is unavailable on this deployment")
    reminders.validate(data.endpoint, data.timezone)
    await db.push_subscriptions.update_one(
        {"endpoint": data.endpoint},
        {"$set": {**data.model_dump(), "student_id": user["_id"]}},
        upsert=True,
    )
    return Response(status_code=204)


@router.delete("/reminders", status_code=204)
async def unsubscribe(user: dict = Depends(student_only), db=Depends(get_database)):
    await db.push_subscriptions.delete_many({"student_id": user["_id"]})
    return Response(status_code=204)


@router.get("/parents", response_model=list[LinkedParent])
async def show_parents(user: dict = Depends(student_only), db=Depends(get_database)):
    return await service.linked_parents(db, user["_id"])


@router.post("/parents/invite", response_model=InviteResult, status_code=201)
async def invite_parent(data: InviteRequest, user: dict = Depends(student_only), db=Depends(get_database)):
    return await service.create_parent_invite(db, user["_id"], str(data.parent_email))


@router.post("/parents/register", response_model=Token, status_code=201)
async def register_parent_from_invite(
    data: ParentInviteRegistration,
    db=Depends(get_database),
):
    parent = await service.register_parent_with_invite(
        db,
        data.code,
        str(data.email),
        data.password,
        data.full_name,
    )
    user_id = str(parent["_id"])
    auth_version = parent.get("auth_version", 0)
    return Token(
        access_token=create_access_token(user_id, parent["role"], auth_version),
        refresh_token=create_refresh_token(user_id, parent["role"], auth_version),
    )


@router.post("/parents/accept", status_code=204)
async def accept_invite(data: InviteAccept, parent: dict = Depends(parent_only), db=Depends(get_database)):
    await service.accept_parent_invite(db, parent, data.code)
    return Response(status_code=204)


@router.delete("/parents/{parent_id}", status_code=204)
async def remove_parent(parent_id: str, user: dict = Depends(student_only), db=Depends(get_database)):
    if not ObjectId.is_valid(parent_id):
        raise NotFoundError(detail="Linked parent account not found")
    await service.unlink_parent(db, user["_id"], ObjectId(parent_id))
    return Response(status_code=204)


@router.post("/reset/request", status_code=202)
async def request_reset(data: ResetRequest, background_tasks: BackgroundTasks, db=Depends(get_database)):
    if not service.email_is_ready():
        raise ServiceUnavailableError(detail="Email recovery is unavailable on this deployment")
    background_tasks.add_task(service.request_password_reset, db, data.email)
    return {"message": "If an active account exists, a password reset link will be sent."}


@router.post("/reset/confirm", status_code=204)
async def reset_password(data: ResetConfirmation, db=Depends(get_database)):
    await service.confirm_password_reset(db, data.token, data.password)
    return Response(status_code=204)


@router.post("/deletion", response_model=DeletionReceipt, status_code=202)
async def request_deletion(data: DeletionRequest, user: dict = Depends(student_only), db=Depends(get_database)):
    return await service.request_deletion(db, user, data.password)


@router.post("/deletion/status", response_model=DeletionReceipt)
async def deletion_status(data: DeletionReceiptRequest, db=Depends(get_database)):
    return await service.deletion_status(db, data.receipt)
