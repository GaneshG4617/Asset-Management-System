from pydantic import BaseModel, EmailStr, Field

from app.core.access import USER_ROLE
from app.schemas.auth import UserOut


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=6)
    role: str = USER_ROLE
    permissions: dict[str, str] = {}


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    role: str | None = None
    permissions: dict[str, str] | None = None


class UserListOut(UserOut):
    pass
