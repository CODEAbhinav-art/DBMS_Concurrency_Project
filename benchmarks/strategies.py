"""
Three PostgreSQL concurrency strategies evaluated in SeatLock benchmarks:

1. select_for_update:   READ COMMITTED + SELECT ... FOR UPDATE on trip_seats
2. conditional_update:  READ COMMITTED + single atomic UPDATE ... WHERE status = 'AVAILABLE' RETURNING
3. serializable:        ISOLATION LEVEL SERIALIZABLE + bounded retry (backoff + jitter on SQLSTATE 40001)
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random
import secrets
import time
import uuid
from typing import Callable, Dict, Literal

import psycopg.errors
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.db.models.idempotency import IdempotencyRecord
from app.db.models.outbox import OutboxEvent
from app.db.models.reservation import Reservation
from app.db.models.trip_seat import TripSeat
from app.db.models.user import User
from app.services.idempotency import check_idempotency_record, compute_request_hash
from app.services.pricing import calculate_pricing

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


def _run_select_for_update(
    session: Session,
    trip_id: uuid.UUID,
    seat_id: uuid.UUID,
    base_fare: Decimal,
    surcharge: Decimal,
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
        {"tripId": str(trip_id), "seatId": str(seat_id), "email": user_email}
    )
    cached = check_idempotency_record(session, user.id, idempotency_key, payload_hash)
    if cached is not None:
        return ("SUCCESS", cached["reservationId"])

    trip_seat = session.execute(
        select(TripSeat)
        .where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_id)
        .with_for_update()
    ).scalar_one_or_none()

    if not trip_seat or trip_seat.status != "AVAILABLE":
        session.rollback()
        return ("CONFLICT", "SEAT_UNAVAILABLE")

    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)

    pricing = calculate_pricing(base_fare, surcharge)
    res_ref = f"SL-B-{secrets.token_hex(4).upper()}"
    expires_at = db_now + timedelta(minutes=10)

    reservation = Reservation(
        id=uuid.uuid4(),
        reservation_reference=res_ref,
        user_id=user.id,
        trip_id=trip_id,
        seat_id=seat_id,
        status="HELD",
        hold_expiration_timestamp=expires_at,
        base_fare=pricing.base_fare,
        seat_surcharge=pricing.berth_modifier,
        reservation_fee=pricing.reservation_fee,
        service_charge=pricing.service_fee,
        total_amount=pricing.total_amount,
        currency="INR",
        created_at=db_now,
        updated_at=db_now,
    )
    session.add(reservation)

    trip_seat.status = "HELD"
    trip_seat.held_expires_at = expires_at
    trip_seat.version += 1
    trip_seat.updated_at = db_now

    session.add(
        OutboxEvent(
            event_type="RESERVATION_HELD",
            aggregate_id=res_ref,
            payload={"reservationId": res_ref, "tripId": str(trip_id), "seatId": str(seat_id)},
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
            stored_response={"reservationId": res_ref, "status": "HELD"},
            reservation_id=reservation.id,
            created_at=db_now,
            updated_at=db_now,
        )
    )
    session.commit()
    return ("SUCCESS", res_ref)


def _run_conditional_update(
    session: Session,
    trip_id: uuid.UUID,
    seat_id: uuid.UUID,
    base_fare: Decimal,
    surcharge: Decimal,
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
        {"tripId": str(trip_id), "seatId": str(seat_id), "email": user_email}
    )
    cached = check_idempotency_record(session, user.id, idempotency_key, payload_hash)
    if cached is not None:
        return ("SUCCESS", cached["reservationId"])

    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)
    expires_at = db_now + timedelta(minutes=10)

    claimed = session.execute(
        text(
            """
            UPDATE trip_seats
            SET status = 'HELD',
                held_expires_at = :exp,
                version = version + 1,
                updated_at = :now
            WHERE trip_id = :t
              AND seat_id = :s
              AND status = 'AVAILABLE'
            RETURNING id
            """
        ),
        {"t": trip_id, "s": seat_id, "exp": expires_at, "now": db_now},
    ).scalar_one_or_none()

    if claimed is None:
        session.rollback()
        return ("CONFLICT", "CONDITIONAL_UPDATE_ZERO_ROWS")

    pricing = calculate_pricing(base_fare, surcharge)
    res_ref = f"SL-C-{secrets.token_hex(4).upper()}"
    reservation = Reservation(
        id=uuid.uuid4(),
        reservation_reference=res_ref,
        user_id=user.id,
        trip_id=trip_id,
        seat_id=seat_id,
        status="HELD",
        hold_expiration_timestamp=expires_at,
        base_fare=pricing.base_fare,
        seat_surcharge=pricing.berth_modifier,
        reservation_fee=pricing.reservation_fee,
        service_charge=pricing.service_fee,
        total_amount=pricing.total_amount,
        currency="INR",
        created_at=db_now,
        updated_at=db_now,
    )
    session.add(reservation)
    session.add(
        OutboxEvent(
            event_type="RESERVATION_HELD",
            aggregate_id=res_ref,
            payload={"reservationId": res_ref, "tripId": str(trip_id), "seatId": str(seat_id)},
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
            stored_response={"reservationId": res_ref, "status": "HELD"},
            reservation_id=reservation.id,
            created_at=db_now,
            updated_at=db_now,
        )
    )
    session.commit()
    return ("SUCCESS", res_ref)


def _run_serializable_once(
    session: Session,
    trip_id: uuid.UUID,
    seat_id: uuid.UUID,
    base_fare: Decimal,
    surcharge: Decimal,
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
        {"tripId": str(trip_id), "seatId": str(seat_id), "email": user_email}
    )
    cached = check_idempotency_record(session, user.id, idempotency_key, payload_hash)
    if cached is not None:
        return ("SUCCESS", cached["reservationId"])

    trip_seat = session.execute(
        select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_id)
    ).scalar_one_or_none()

    if not trip_seat or trip_seat.status != "AVAILABLE":
        session.rollback()
        return ("CONFLICT", "SEAT_UNAVAILABLE")

    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)
    expires_at = db_now + timedelta(minutes=10)

    pricing = calculate_pricing(base_fare, surcharge)
    res_ref = f"SL-S-{secrets.token_hex(4).upper()}"
    reservation = Reservation(
        id=uuid.uuid4(),
        reservation_reference=res_ref,
        user_id=user.id,
        trip_id=trip_id,
        seat_id=seat_id,
        status="HELD",
        hold_expiration_timestamp=expires_at,
        base_fare=pricing.base_fare,
        seat_surcharge=pricing.berth_modifier,
        reservation_fee=pricing.reservation_fee,
        service_charge=pricing.service_fee,
        total_amount=pricing.total_amount,
        currency="INR",
        created_at=db_now,
        updated_at=db_now,
    )
    session.add(reservation)

    trip_seat.status = "HELD"
    trip_seat.held_expires_at = expires_at
    trip_seat.version += 1
    trip_seat.updated_at = db_now

    session.add(
        OutboxEvent(
            event_type="RESERVATION_HELD",
            aggregate_id=res_ref,
            payload={"reservationId": res_ref, "tripId": str(trip_id), "seatId": str(seat_id)},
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
            stored_response={"reservationId": res_ref, "status": "HELD"},
            reservation_id=reservation.id,
            created_at=db_now,
            updated_at=db_now,
        )
    )
    session.commit()
    return ("SUCCESS", res_ref)


def execute_claim(
    strategy: StrategyName,
    rc_session_factory: sessionmaker,
    serializable_session_factory: sessionmaker,
    trip_id: uuid.UUID,
    seat_id: uuid.UUID,
    base_fare: Decimal,
    surcharge: Decimal,
    user_email: str,
    user_name: str,
    idempotency_key: str,
) -> AttemptOutcome:
    """Execute one booking attempt under the chosen concurrency strategy."""
    start = time.perf_counter()
    retries = 0

    if strategy in ("select_for_update", "conditional_update"):
        fn = _run_select_for_update if strategy == "select_for_update" else _run_conditional_update
        session = rc_session_factory()
        try:
            outcome, detail = fn(
                session, trip_id, seat_id, base_fare, surcharge, user_email, user_name, idempotency_key
            )
            elapsed = (time.perf_counter() - start) * 1000.0
            if outcome == "SUCCESS":
                return AttemptOutcome("SUCCESS", retries, elapsed, reservation_ref=detail)
            return AttemptOutcome("CONFLICT", retries, elapsed, detail=detail)
        except IntegrityError as exc:
            session.rollback()
            elapsed = (time.perf_counter() - start) * 1000.0
            return AttemptOutcome("CONFLICT", retries, elapsed, detail=str(exc.orig))
        except Exception as exc:
            session.rollback()
            elapsed = (time.perf_counter() - start) * 1000.0
            return AttemptOutcome("ERROR", retries, elapsed, detail=str(exc))
        finally:
            session.close()

    # Strategy C: SERIALIZABLE + bounded retry with exponential backoff and jitter
    for attempt in range(MAX_SERIALIZABLE_RETRIES + 1):
        session = serializable_session_factory()
        try:
            outcome, detail = _run_serializable_once(
                session, trip_id, seat_id, base_fare, surcharge, user_email, user_name, idempotency_key
            )
            elapsed = (time.perf_counter() - start) * 1000.0
            if outcome == "SUCCESS":
                return AttemptOutcome("SUCCESS", retries, elapsed, reservation_ref=detail)
            return AttemptOutcome("CONFLICT", retries, elapsed, detail=detail)
        except (DBAPIError, OperationalError) as exc:
            session.rollback()
            if _is_serialization_error(exc) and attempt < MAX_SERIALIZABLE_RETRIES:
                retries += 1
                backoff = min(0.08, (0.004 * (2 ** attempt))) + random.uniform(0.001, 0.008)
                time.sleep(backoff)
                continue
            elapsed = (time.perf_counter() - start) * 1000.0
            if _is_serialization_error(exc):
                # Exhausted retry budget due to serialization contention
                return AttemptOutcome("CONFLICT", retries, elapsed, detail="SERIALIZABLE_RETRY_EXHAUSTED")
            if isinstance(exc, IntegrityError):
                return AttemptOutcome("CONFLICT", retries, elapsed, detail="INTEGRITY_CONFLICT")
            return AttemptOutcome("ERROR", retries, elapsed, detail=str(exc))
        except Exception as exc:
            session.rollback()
            elapsed = (time.perf_counter() - start) * 1000.0
            return AttemptOutcome("ERROR", retries, elapsed, detail=str(exc))
        finally:
            session.close()

    elapsed = (time.perf_counter() - start) * 1000.0
    return AttemptOutcome("CONFLICT", retries, elapsed, detail="RETRY_EXHAUSTED")
