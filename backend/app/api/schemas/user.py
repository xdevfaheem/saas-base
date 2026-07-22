from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

from app.db.models.user import Role


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: Optional[str] = Field(default=None, max_length=128)
    org_name: str = Field(
        min_length=2,
        max_length=128,
        description="Organisation name (auto-created on register)",
    )


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=128)


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserPasswordUpdate(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class UserResponse(BaseModel):
    id: int
    org_id: int
    email: EmailStr
    full_name: Optional[str]
    role: Role
    is_active: bool
    is_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordReset(BaseModel):
    token: str
    new_password: str = Field(min_length=8)


class InviteRequest(BaseModel):
    email: EmailStr
    role: Role = Role.member


class AcceptInvitation(BaseModel):
    token: str
    password: str = Field(min_length=8)
    full_name: Optional[str] = Field(default=None, max_length=128)
