"""
Request/response models for the auth module.

Kept separate from the risk/behavior/chat schemas added in later phases so
each module stays independently readable.
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator
from typing import Annotated

from app.core.object_id import PyObjectId


class UserRole(str, Enum):
    student = "student"
    parent = "parent"
    counselor = "counselor"
    admin = "admin"


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    role: UserRole
    # Only meaningful when role == student; ignored otherwise.
    university_id: str | None = Field(default=None, max_length=120)
    program: str | None = Field(default=None, max_length=120)
    semester: int | None = Field(default=None, ge=1, le=20)
    is_fast_student: bool = False
    allow_wellbeing_analysis: bool = False

    @field_validator("password")
    @classmethod
    def fit_password_hash(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        return value


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: PyObjectId = Field(alias="_id")
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime
    is_fast_student: bool = False

    model_config = {"populate_by_name": True}


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: str  # user_id
    role: UserRole
    exp: int
    type: str  # "access" | "refresh"


class RefreshRequest(BaseModel):
    refresh_token: str
