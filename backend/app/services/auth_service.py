"""
Authentication & PostgreSQL-backed Session Management Service.

Uses Python stdlib `hashlib.scrypt` + constant-time `hmac.compare_digest`
for password hashing, and stores SHA-256 hashes of opaque bearer tokens
in the `user_sessions` table.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.user import User
from app.db.models.user_session import UserSession
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    RegisterRequest,
    UserProfileResponse,
)

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SESSION_TTL_HOURS = 24


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=32,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: Optional[str]) -> bool:
    if not stored_hash:
        return False
    try:
        scheme, n_s, r_s, p_s, salt_hex, hash_hex = stored_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _to_user_profile(user: User) -> UserProfileResponse:
    return UserProfileResponse(
        id=str(user.id),
        fullName=user.full_name,
        email=user.email,
        phoneNumber=user.phone_number,
        role=user.role,  # type: ignore[arg-type]
    )


def _create_session_for_user(session: Session, user: User) -> AuthSessionResponse:
    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)
    expires_at = db_now + timedelta(hours=SESSION_TTL_HOURS)
    raw_token = secrets.token_urlsafe(32)

    user_sess = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=expires_at,
        created_at=db_now,
    )
    session.add(user_sess)
    session.commit()

    return AuthSessionResponse(
        accessToken=raw_token,
        tokenType="Bearer",
        expiresAt=expires_at.isoformat(),
        user=_to_user_profile(user),
    )


def register_user(session: Session, req: RegisterRequest) -> AuthSessionResponse:
    email_norm = req.email.strip().lower()
    if "@" not in email_norm or "." not in email_norm.split("@")[-1]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_ERROR", "message": "Please enter a valid email address."},
        )

    existing = session.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_ALREADY_REGISTERED", "message": f"An account with {email_norm} already exists."},
        )

    user = User(
        full_name=req.fullName.strip(),
        email=email_norm,
        phone_number=req.phoneNumber.strip() if req.phoneNumber else None,
        password_hash=hash_password(req.password),
        role="CUSTOMER",
    )
    session.add(user)
    session.flush()
    return _create_session_for_user(session, user)


def login_user(session: Session, req: LoginRequest) -> AuthSessionResponse:
    email_norm = req.email.strip().lower()
    user = session.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )
    return _create_session_for_user(session, user)


def get_user_by_token(session: Session, raw_token: str) -> User:
    token_digest = hash_token(raw_token)
    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)

    row = session.execute(
        select(UserSession, User)
        .join(User, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == token_digest,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > db_now,
        )
    ).first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Authentication session is missing, expired, or signed out."},
        )
    return row[1]


def logout_session(session: Session, raw_token: str) -> None:
    token_digest = hash_token(raw_token)
    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)

    user_sess = session.execute(
        select(UserSession).where(UserSession.token_hash == token_digest)
    ).scalar_one_or_none()
    if user_sess and user_sess.revoked_at is None:
        user_sess.revoked_at = db_now
        session.commit()
