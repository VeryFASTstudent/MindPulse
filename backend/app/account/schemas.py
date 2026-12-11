from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

from app.core.object_id import PyObjectId


class StudentProfile(BaseModel):
    program: str | None = Field(default=None, max_length=120)
    typical_sleep_hours: float | None = Field(default=None, ge=0, le=24)
    typical_workload: int | None = Field(default=None, ge=1, le=10)
    reminder_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class InviteRequest(BaseModel):
    parent_email: EmailStr


class InviteResult(BaseModel):
    message: str
    invite_code: str | None = None
    expires_at: datetime


class InviteAccept(BaseModel):
    code: str = Field(min_length=20, max_length=100)


class ParentInviteRegistration(BaseModel):
    code: str = Field(min_length=20, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)
    ]

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        return value


class LinkedParent(BaseModel):
    parent_id: PyObjectId
    full_name: str
    email: EmailStr


class ResetRequest(BaseModel):
    email: EmailStr


class ResetConfirmation(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def validate_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        return value


class DeletionRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class DeletionReceiptRequest(BaseModel):
    receipt: str = Field(min_length=20, max_length=100)


class DeletionReceipt(BaseModel):
    receipt: str | None = None
    status: Literal["pending", "complete"]
    requested_at: datetime
    completed_at: datetime | None = None


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=80, max_length=96, pattern=r"^[\w-]+=*$")
    auth: str = Field(min_length=20, max_length=28, pattern=r"^[\w-]+=*$")


class PushSubscription(BaseModel):
    endpoint: str = Field(max_length=750)
    keys: PushKeys
    timezone: str = Field(max_length=100)
