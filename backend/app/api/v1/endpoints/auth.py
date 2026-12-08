from typing import Dict, Optional
from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.api.deps import extract_bearer_token, get_current_user
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    RegisterRequest,
    UserProfileResponse,
)
from app.services import auth_service

router = APIRouter()


@router.post("/auth/register", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
def post_register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Register a new customer account and issue a PostgreSQL-backed session token."""
    return auth_service.register_user(db, payload)


@router.post("/auth/login", response_model=AuthSessionResponse)
def post_login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Authenticate an existing user and issue a session token."""
    return auth_service.login_user(db, payload)


@router.post("/auth/logout")
def post_logout(
    authorization: Optional[str] = Header(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, bool]:
    """Revoke the active bearer session in PostgreSQL."""
    token = extract_bearer_token(authorization)
    auth_service.logout_session(db, token)
    return {"success": True}


@router.get("/auth/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    """Return the currently authenticated user's profile."""
    return UserProfileResponse(
        id=str(current_user.id),
        fullName=current_user.full_name,
        email=current_user.email,
        phoneNumber=current_user.phone_number,
        role=current_user.role,  # type: ignore[arg-type]
    )
