import hashlib
import json
from typing import Any, Dict, Optional, Tuple
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.db.models.idempotency import IdempotencyRecord


def compute_request_hash(payload: Dict[str, Any]) -> str:
    """
    Computes deterministic SHA-256 hash of canonicalized JSON request payload.
    """
    canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def check_idempotency_record(
    session: Session,
    user_id: uuid.UUID,
    idempotency_key: str,
    request_hash: str,
) -> Optional[Dict[str, Any]]:
    """
    Checks if an idempotency key already exists for this user:
    - If found with SUCCEEDED and matching hash: returns stored response to replay.
    - If found with different hash: raises HTTP 422 Unprocessable Entity.
    - If found with STARTED: raises HTTP 409 Conflict.
    - If not found: returns None.
    """
    stmt = (
        select(IdempotencyRecord)
        .where(
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
        .with_for_update()
    )
    existing = session.execute(stmt).scalar_one_or_none()
    if not existing:
        return None

    if existing.processing_status == "STARTED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CONCURRENT_IDEMPOTENT_REQUEST",
                "message": "Another concurrent request with this Idempotency-Key is actively processing.",
                "details": {"idempotencyKey": idempotency_key, "retryable": True},
            },
        )

    if existing.request_hash != request_hash:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH",
                "message": "The provided Idempotency-Key has already been used with a different request payload.",
                "details": {"idempotencyKey": idempotency_key, "retryable": False},
            },
        )

    return existing.stored_response
