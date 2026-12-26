import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class MembershipCreate(BaseModel):
    email: EmailStr
    role: Literal["admin", "member"] = "member"


class MembershipRoleUpdate(BaseModel):
    role: Literal["owner", "admin", "member"]


class MembershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    email: EmailStr
    display_name: str
    role: str
