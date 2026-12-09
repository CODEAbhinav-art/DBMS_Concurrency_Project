"""
Three PostgreSQL concurrency strategies evaluated on SeatLock's segment-allocation schema:

1. select_for_update:   READ COMMITTED + SELECT ... FOR UPDATE on run_seats + overlap check
2. conditional_update:  READ COMMITTED + optimistic overlap check guarded by GiST excl_seat_allocation_no_overlap
3. serializable:        ISOLATION LEVEL SERIALIZABLE + bounded retry (backoff + jitter on 40001/40P01)
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random
import secrets
import time
import uuid
from typing import Literal

import psycopg.errors
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.db.models.booking import Booking, BookingPassenger, SeatAllocation
from app.db.models.idempotency import IdempotencyRecord
from app.db.models.outbox import OutboxEvent
from app.db.models.train_run import RunSeat
from app.db.models.user import User
from app.services.idempotency import check_idempotency_record, compute_request_hash

StrategyName = Literal["select_for_update", "conditional_update", "serializable"]
MAX_SERIALIZABLE_RETRIES = 5


@dataclass(frozen=True)
class AttemptOutcome:
    outcome: Literal["SUCCESS", "CONFLICT", "ERROR"]
    retries: int
    latency_ms: float
    reservation_ref: str | None = None
    detail: str | None = None


def _get_or_create_bench_user(session: Session, email: str, full_name: str) -> User:
    stmt = select(User).where(User.email == email)
    user = session.execute(stmt).scalar_one_or_none()
    if not user:
        try:
            with session.begin_nested():
                user = User(full_name=full_name, email=email, phone_number="+91 90000 00000")
                session.add(user)
                session.flush()
        except IntegrityError:
            user = session.execute(stmt).scalar_one()
    return user


def _is_serialization_error(exc: BaseException) -> bool:
    orig = getattr(exc, "orig", exc)
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate in ("40001", "40P01"):
        return True
    return isinstance(orig, (psycopg.errors.SerializationFailure, psycopg.errors.DeadlockDetected))


def _is_exclusion_error(exc: BaseException) -> bool:
    orig = getattr(exc, "orig", exc)
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate == "23P01":
        return True
    return isinstance(orig, psycopg.errors.ExclusionViolation)


def _insert_segment_allocation(
    session: Session,
    *,
    user: User,
    train_run_id: uuid.UUID,
    run_seat_id: uuid.UUID,
    class_id: uuid.UUID,
    from_seq: int,
    to_seq: int,
    idempotency_key: str,
    payload_hash: str,
    prefix: str,
) -> str:
    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)
    expires_at = db_now + timedelta(minutes=10)
    pnr = f"SL-{prefix}-{secrets.token_hex(4).upper()}"

    bk = Booking(
        booking_id=uuid.uuid4(),
        pnr=pnr,
        user_id=user.id,
        train_run_id=train_run_id,
        class_id=class_id,
        from_stop_sequence=from_seq,
        to_stop_sequence=to_seq,
        booking_status="HELD",
        hold_expires_at=expires_at,
        distance_km=(to_seq - from_seq) * 250,
        base_fare=Decimal("320.00"),
        distance_charge=Decimal("450.00"),
        reservation_charge=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        per_passenger_fare=Decimal("920.00"),
        passenger_count=1,
        total_amount=Decimal("920.00"),
        currency="INR",
        created_at=db_now,
        updated_at=db_now,
    )
    session.add(bk)
    session.flush()

    pax = BookingPassenger(
        passenger_id=uuid.uuid4(),
        booking_id=bk.booking_id,
        passenger_number=1,
        passenger_name=user.full_name,
        age=28,
        gender="MALE",
    )
    session.add(pax)
    session.flush()

    session.add(
        SeatAllocation(
            allocation_id=uuid.uuid4(),
            booking_id=bk.booking_id,
            passenger_id=pax.passenger_id,
            train_run_id=train_run_id,
            run_seat_id=run_seat_id,
            from_stop_sequence=from_seq,
            to_stop_sequence=to_seq,
            status="HELD",
            expires_at=expires_at,
            created_at=db_now,
            updated_at=db_now,
        )
    )
    session.add(
        OutboxEvent(
            event_type="BOOKING_HELD",
            aggregate_id=pnr,
            payload={"pnr": pnr, "trainRunId": str(train_run_id), "from": from_seq, "to": to_seq},
            processing_status="PENDING",
            created_at=db_now,
        )
    )
    session.add(
        IdempotencyRecord(
            user_id=user.id,
            idempotency_key=idempotency_key,
            request_hash=payload_hash,
            processing_status="SUCCEEDED",
            stored_response={"pnr": pnr, "status": "HELD"},
            booking_id=bk.booking_id,
            created_at=db_now,
            updated_at=db_now,
        )
    )
    session.commit()
    return pnr


def _run_once(
    strategy: StrategyName,
    session: Session,
    *,
    train_run_id: uuid.UUID,
    run_seat_id: uuid.UUID,
    class_id: uuid.UUID,
    from_seq: int,
    to_seq: int,
    user_email: str,
    user_name: str,
    idempotency_key: str,
) -> tuple[str, str]:
    user = _get_or_create_bench_user(session, user_email, user_name)
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": f"{user.id}:{idempotency_key}"},
    )
    payload_hash = compute_request_hash(
        {
            "trainRunId": str(train_run_id),
            "runSeatId": str(run_seat_id),
            "from": from_seq,
            "to": to_seq,
            "email": user_email,
        }
    )
    cached = check_idempotency_record(session, user.id, idempotency_key, payload_hash)
    if cached is not None:
        return ("SUCCESS", cached["pnr"])

    if strategy == "select_for_update":
        rs = session.execute(
            select(RunSeat).where(RunSeat.run_seat_id == run_seat_id).with_for_update()
        ).scalar_one_or_none()
        if not rs or not rs.is_enabled:
            session.rollback()
            return ("CONFLICT", "RUN_SEAT_UNAVAILABLE")

    overlap = session.execute(
        text(
            """
            SELECT COUNT(*) FROM seat_allocations
            WHERE run_seat_id = :rsid
              AND status IN ('HELD', 'CONFIRMED')
              AND from_stop_sequence < :to_seq
              AND to_stop_sequence > :from_seq
            """
        ),
        {"rsid": run_seat_id, "from_seq": from_seq, "to_seq": to_seq},
    ).scalar_one()

    if overlap > 0:
        session.rollback()
        return ("CONFLICT", f"SEGMENT_OVERLAP [{from_seq},{to_seq})")

    prefix = {"select_for_update": "SFU", "conditional_update": "GIST", "serializable": "SER"}[strategy]
    pnr = _insert_segment_allocation(
        session,
        user=user,
        train_run_id=train_run_id,
        run_seat_id=run_seat_id,
        class_id=class_id,
        from_seq=from_seq,
        to_seq=to_seq,
        idempotency_key=idempotency_key,
        payload_hash=payload_hash,
        prefix=prefix,
    )
    return ("SUCCESS", pnr)


def execute_segment_claim(
    strategy: StrategyName,
    rc_session_factory: sessionmaker,
    serializable_session_factory: sessionmaker,
    *,
    train_run_id: uuid.UUID,
    run_seat_id: uuid.UUID,
    class_id: uuid.UUID,
    from_seq: int,
    to_seq: int,
    user_email: str,
    user_name: str,
    idempotency_key: str,
) -> AttemptOutcome:
    """Execute one client attempt with bounded serialization retry when strategy == 'serializable'."""
    t0 = time.perf_counter()
    retries = 0
    factory = serializable_session_factory if strategy == "serializable" else rc_session_factory
    max_attempts = MAX_SERIALIZABLE_RETRIES + 1 if strategy == "serializable" else 1

    for attempt in range(max_attempts):
        session = factory()
        try:
            status_str, detail = _run_once(
                strategy,
                session,
                train_run_id=train_run_id,
                run_seat_id=run_seat_id,
                class_id=class_id,
                from_seq=from_seq,
                to_seq=to_seq,
                user_email=user_email,
                user_name=user_name,
                idempotency_key=idempotency_key,
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            if status_str == "SUCCESS":
                return AttemptOutcome(outcome="SUCCESS", retries=retries, latency_ms=elapsed_ms, reservation_ref=detail)
            return AttemptOutcome(outcome="CONFLICT", retries=retries, latency_ms=elapsed_ms, detail=detail)
        except IntegrityError as exc:
            session.rollback()
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            if _is_exclusion_error(exc):
                return AttemptOutcome(
                    outcome="CONFLICT",
                    retries=retries,
                    latency_ms=elapsed_ms,
                    detail="EXCLUSION_CONSTRAINT_BLOCK",
                )
            return AttemptOutcome(outcome="ERROR", retries=retries, latency_ms=elapsed_ms, detail=str(exc))
        except (DBAPIError, OperationalError) as exc:
            session.rollback()
            if strategy == "serializable" and _is_serialization_error(exc) and attempt < MAX_SERIALIZABLE_RETRIES:
                retries += 1
                backoff = min(0.08, 0.005 * (2 ** attempt)) + random.uniform(0.001, 0.008)
                time.sleep(backoff)
                continue
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            if _is_serialization_error(exc):
                return AttemptOutcome(
                    outcome="CONFLICT",
                    retries=retries,
                    latency_ms=elapsed_ms,
                    detail="SERIALIZABLE_RETRY_EXHAUSTED",
                )
            return AttemptOutcome(outcome="ERROR", retries=retries, latency_ms=elapsed_ms, detail=str(exc))
        except Exception as exc:
            session.rollback()
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return AttemptOutcome(outcome="ERROR", retries=retries, latency_ms=elapsed_ms, detail=str(exc))
        finally:
            session.close()

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return AttemptOutcome(outcome="CONFLICT", retries=retries, latency_ms=elapsed_ms, detail="RETRY_EXHAUSTED")
