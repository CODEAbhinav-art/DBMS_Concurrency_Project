from typing import Literal, Optional
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    phoneNumber: Optional[str] = Field(default=None, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class UserProfileResponse(BaseModel):
    id: str
    fullName: str
    email: str
    phoneNumber: Optional[str] = None
    role: Literal["CUSTOMER", "OPERATOR", "ADMIN"]


class AuthSessionResponse(BaseModel):
    accessToken: str
    tokenType: str = "Bearer"
    expiresAt: str
    user: UserProfileResponse
