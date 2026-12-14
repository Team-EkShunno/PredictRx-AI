"""Authentication and user management schemas."""

from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserLogin(BaseModel):
    """Payload for clinician login."""

    email: EmailStr
    password: str = Field(..., min_length=6)

    @field_validator("email", mode="before")
    @classmethod
    def sanitize_email(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip().lower()
        return v


class UserCreate(BaseModel):
    """Payload for clinician registration."""

    email: EmailStr
    password: str = Field(..., min_length=8)
    full_name: str = Field(..., min_length=2, max_length=255)
    role: str = Field("doctor", description="doctor, clinical_pharmacist, pharmacist, or reviewer")
    bmdc_number: Optional[str] = Field(None, max_length=50)
    department: Optional[str] = Field(None, max_length=100)
    preferred_language: str = Field("en", description="Preferred interface language (en or bn)")

    @field_validator("email", mode="before")
    @classmethod
    def sanitize_email(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_validator("full_name", mode="before")
    @classmethod
    def sanitize_full_name(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip()
        return v

    @field_validator("role", mode="before")
    @classmethod
    def sanitize_role(cls, v: Any) -> str:
        if isinstance(v, str):
            normalized = v.strip().lower()
            if normalized in ("doctor", "clinical_pharmacist", "pharmacist", "reviewer"):
                return normalized
        return "doctor"

    @field_validator("preferred_language", mode="before")
    @classmethod
    def sanitize_language(cls, v: Any) -> str:
        if isinstance(v, str) and v.strip().lower() in ("bn", "en"):
            return v.strip().lower()
        return "en"

    @field_validator("bmdc_number", "department", mode="before")
    @classmethod
    def sanitize_optional_str(cls, v: Any) -> Optional[str]:
        if isinstance(v, str):
            cleaned = v.strip()
            return cleaned if cleaned else None
        return None


class PreferencesUpdate(BaseModel):
    """Payload for updating user preferences."""

    preferred_language: Literal["en", "bn"] = Field(..., description="Preferred interface language (en or bn)")


class UserResponse(BaseModel):
    """Public user identity response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    role: str
    bmdc_number: Optional[str] = None
    department: Optional[str] = None
    preferred_language: str = "en"
    is_active: bool
    created_at: datetime


class Token(BaseModel):
    """JWT bearer token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class TokenPayload(BaseModel):
    """Decoded JWT payload."""

    sub: str
    exp: int
    role: Optional[str] = None
