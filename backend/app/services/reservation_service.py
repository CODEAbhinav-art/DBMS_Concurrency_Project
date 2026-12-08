from typing import Dict, Any, Optional, Tuple, Literal
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import uuid
import secrets
from sqlalchemy import select, and_, text
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status

from app.db.models.trip import Trip
from app.db.models.seat import Seat
from app.db.models.coach import Coach
from app.db.models.trip_seat import TripSeat
from app.db.models.reservation import Reservation
from app.db.models.user import User
from app.db.models.outbox import OutboxEvent
from app.db.models.idempotency import IdempotencyRecord
from app.db.models.payment_attempt import PaymentAttempt
from app.services.pricing import calculate_pricing
from app.services.payment_simulator import simulate_payment
from app.services.trips_service import trip_to_response
from app.services.idempotency import compute_request_hash, check_idempotency_record
from app.schemas.reservations import (
    ReservationHoldRequest,
    ReservationHoldResponse,
    ReservationResponse,
    PassengerSchema,
    FareBreakdownSchema,
    PaymentAttemptSchema,
)


def get_or_create_user(session: Session, passenger: PassengerSchema) -> User:
    """
    Demo user resolution:
    Finds existing seeded user by email, or creates a passenger user record.
    Thread-safe against concurrent user registration race conditions.
    """
    stmt = select(User).where(User.email == passenger.email)
    user = session.execute(stmt).scalar_one_or_none()
    if not user:
        try:
            with session.begin_nested():
                user = User(
                    full_name=passenger.fullName,
                    email=passenger.email,
                    phone_number=passenger.phoneNumber,
                )
                session.add(user)
                session.flush()
        except IntegrityError:
            user = session.execute(stmt).scalar_one()
    return user


def create_reservation_hold(
    session: Session,
    data: ReservationHoldRequest,
    idempotency_key: Optional[str] = None,
    authenticated_user: Optional[User] = None,
) -> Dict[str, Any]:
    """
    Creates a temporary 10-minute seat hold with strict row-level locking,
    lazy expiry, idempotency, and transactional consistency.
    When `authenticated_user` is provided, reservation ownership and idempotency
    scope bind strictly to `authenticated_user.id`.
    """
    try:
        t_uuid = uuid.UUID(data.tripId)
        s_uuid = uuid.UUID(data.seatId)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "VALIDATION_ERROR",
                "message": "Invalid tripId or seatId format; valid UUID required.",
                "details": {"tripId": data.tripId, "seatId": data.seatId, "retryable": False},
            },
        )

    # 1. User & Idempotency check
    if authenticated_user is not None:
        user = authenticated_user
    elif data.passenger is not None:
        user = get_or_create_user(session, data.passenger)
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Authentication required to hold a seat."},
        )

    request_hash = ""
    if idempotency_key:
        # Serialize the absent-record case as well as existing records. The lock
        # lives only for this transaction and is scoped to the user and key.
        session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
                        {"scope": f"{user.id}:{idempotency_key}"})
        request_hash = compute_request_hash(data.model_dump())
        cached_response = check_idempotency_record(session, user.id, idempotency_key, request_hash)
        if cached_response is not None:
            return cached_response

    # 2. Consistent Row-Lock Order (Part 7):
    # Lock the trip_seats row using SELECT ... FOR UPDATE
    stmt_lock = (
        select(TripSeat)
        .where(
            TripSeat.trip_id == t_uuid,
            TripSeat.seat_id == s_uuid,
        )
        .with_for_update()
    )
    trip_seat = session.execute(stmt_lock).scalar_one_or_none()

    if not trip_seat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "SEAT_NOT_FOUND",
                "message": f"Seat {data.seatId} does not exist in inventory for trip {data.tripId}.",
                "details": {"tripId": data.tripId, "seatId": data.seatId, "retryable": False},
            },
        )

    # Database server time
    db_now = session.execute(text("SELECT clock_timestamp()")).scalar()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)

    # 3. Handle Current Inventory State & Lazy Expiry (Part 4)
    if trip_seat.status == "BOOKED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "SEAT_UNAVAILABLE",
                "message": f"Seat {data.seatNumber or data.seatId} is already booked.",
                "details": {"tripId": data.tripId, "seatId": data.seatId, "conflictType": "BOOKED", "retryable": False},
            },
        )

    if trip_seat.status == "DISABLED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "SEAT_UNAVAILABLE",
                "message": f"Seat {data.seatNumber or data.seatId} is disabled for maintenance or crew reserve.",
                "details": {"tripId": data.tripId, "seatId": data.seatId, "conflictType": "DISABLED", "retryable": False},
            },
        )

    if trip_seat.status == "HELD":
        # Check lazy expiration
        if trip_seat.held_expires_at and trip_seat.held_expires_at < db_now:
            # Hold has expired! Find the prior active HELD reservation and transition it to EXPIRED
            stmt_held_res = (
                select(Reservation)
                .where(
                    Reservation.trip_id == t_uuid,
                    Reservation.seat_id == s_uuid,
                    Reservation.status == "HELD",
                )
                .with_for_update()
            )
            old_res = session.execute(stmt_held_res).scalar_one_or_none()
            if old_res:
                old_res.status = "EXPIRED"
                old_res.updated_at = db_now
            trip_seat.status = "AVAILABLE"
            trip_seat.held_expires_at = None
        else:
            # Active, unexpired hold by another session
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CONCURRENCY_CONFLICT",
                    "message": f"Seat {data.seatNumber or data.seatId} was just acquired by another concurrent session.",
                    "details": {
                        "tripId": data.tripId,
                        "seatId": data.seatId,
                        "conflictType": "HELD_BY_ANOTHER_CLIENT",
                        "retryable": False,
                    },
                },
            )

    # 4. Fetch Trip, Seat & Coach details for pricing & response
    stmt_trip = select(Trip).where(Trip.id == t_uuid)
    trip = session.execute(stmt_trip).scalar_one()

    stmt_seat = select(Seat, Coach.coach_code).join(Coach, Seat.coach_id == Coach.id).where(Seat.id == s_uuid)
    seat_row = session.execute(stmt_seat).first()
    if not seat_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Seat definition not found.")
    seat, coach_code = seat_row

    # 5. Calculate Pricing Server-Side (Part 9)
    pricing = calculate_pricing(trip.base_fare, trip_seat.fare_surcharge)

    # 6. Generate Reservation Reference and Expiry
    random_digits = secrets.randbelow(90000000) + 10000000
    reservation_ref = f"SL-{db_now.year}-{random_digits}"
    hold_expires_at = db_now + timedelta(minutes=10)

    # 7. Create Reservation Record
    reservation = Reservation(
        id=uuid.uuid4(),
        reservation_reference=reservation_ref,
        user_id=user.id,
        trip_id=t_uuid,
        seat_id=s_uuid,
        status="HELD",
        hold_expiration_timestamp=hold_expires_at,
        base_fare=pricing.base_fare,
        seat_surcharge=pricing.berth_modifier,
        reservation_fee=pricing.reservation_fee,
        service_charge=pricing.service_fee,
        total_amount=pricing.total_amount,
        currency=trip.currency,
        created_at=db_now,
        updated_at=db_now,
    )
    session.add(reservation)

    # 8. Update TripSeat Inventory
    trip_seat.status = "HELD"
    trip_seat.held_expires_at = hold_expires_at
    trip_seat.version += 1
    trip_seat.updated_at = db_now

    # 9. Transactional Outbox Event
    outbox = OutboxEvent(
        event_type="RESERVATION_HELD",
        aggregate_id=reservation_ref,
        payload={
            "reservationId": reservation_ref,
            "tripId": str(t_uuid),
            "seatId": str(s_uuid),
            "seatNumber": seat.seat_number,
            "coachCode": coach_code,
            "userEmail": user.email,
            "totalFare": float(pricing.total_amount),
            "holdExpiresAt": hold_expires_at.isoformat(),
        },
        processing_status="PENDING",
        created_at=db_now,
    )
    session.add(outbox)

    response_data = {
        "reservationId": reservation_ref,
        "tripId": str(t_uuid),
        "seatId": str(s_uuid),
        "seatNumber": seat.seat_number,
        "coachCode": coach_code,
        "seatPosition": seat.berth_classification,
        "passenger": {
            "fullName": user.full_name,
            "email": user.email,
            "phoneNumber": user.phone_number,
        },
        "status": "HELD",
        "holdExpiresAt": hold_expires_at.isoformat(),
        "totalFare": float(pricing.total_amount),
        "currency": trip.currency,
    }

    # 10. Persist Idempotency Record
    if idempotency_key:
        idemp_rec = IdempotencyRecord(
            user_id=user.id,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            processing_status="SUCCEEDED",
            stored_response=response_data,
            reservation_id=reservation.id,
            created_at=db_now,
            updated_at=db_now,
        )
        session.add(idemp_rec)

    # 11. Atomic Commit (Protected by Invariant A Partial Unique Index)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        # Invariant A or Composite FK caught
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CONCURRENCY_CONFLICT",
                "message": f"Seat {seat.seat_number} was just acquired by another concurrent session.",
                "details": {
                    "tripId": str(t_uuid),
                    "seatId": str(s_uuid),
                    "conflictType": "PARTIAL_INDEX_VIOLATION",
                    "retryable": False,
                },
            },
        )

    return response_data


def get_reservation_by_ref(
    session: Session,
    identifier: str,
    actor_user: Optional[User] = None,
) -> Optional[ReservationResponse]:
    """
    Fetches full reservation details by UUID or reservation reference.
    Enforces ownership when `actor_user` is provided (owner or OPERATOR).
    """
    query = (
        select(Reservation, Seat, Coach.coach_code, User)
        .join(Seat, Reservation.seat_id == Seat.id)
        .join(Coach, Seat.coach_id == Coach.id)
        .join(User, Reservation.user_id == User.id)
        .options(
            selectinload(Reservation.trip).selectinload(Trip.coaches),
            selectinload(Reservation.payment_attempts),
        )
    )

    try:
        r_uuid = uuid.UUID(identifier)
        query = query.where(Reservation.id == r_uuid)
    except ValueError:
        query = query.where(Reservation.reservation_reference == identifier.strip())

    row = session.execute(query).first()
    if not row:
        return None

    res, seat, coach_code, user = row
    if actor_user is not None and res.user_id != actor_user.id and actor_user.role != "OPERATOR":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "RESERVATION_ACCESS_DENIED",
                "message": "You do not have permission to access this reservation.",
            },
        )
    trip_resp = trip_to_response(res.trip, session)

    return ReservationResponse(
        id=res.reservation_reference,
        reservationId=res.reservation_reference,
        trip=trip_resp,
        coachCode=coach_code,
        seatNumber=seat.seat_number,
        seatPosition=seat.berth_classification,
        passenger=PassengerSchema(
            fullName=user.full_name,
            email=user.email,
            phoneNumber=user.phone_number,
        ),
        status=res.status,
        createdAt=res.created_at.isoformat(),
        heldExpiresAt=res.hold_expiration_timestamp.isoformat() if res.hold_expiration_timestamp else None,
        confirmedAt=res.confirmation_timestamp.isoformat() if res.confirmation_timestamp else None,
        fareBreakdown=FareBreakdownSchema(
            baseFare=float(res.base_fare),
            berthModifier=float(res.seat_surcharge),
            reservationFee=float(res.reservation_fee),
            serviceFee=float(res.service_charge),
            total=float(res.total_amount),
        ),
        paymentAttempts=[
            PaymentAttemptSchema(
                id=str(pa.id),
                amount=float(pa.amount),
                currency=pa.currency,
                paymentMethod=pa.payment_method,
                status=pa.status,
                providerReference=pa.provider_reference,
                failureReason=pa.failure_reason,
                createdAt=pa.created_at.isoformat(),
            )
            for pa in res.payment_attempts
        ],
    )


def confirm_reservation(
    session: Session,
    identifier: str,
    payment_method: str = "SIMULATED_CARD",
    payment_outcome: Literal["SUCCESS", "FAILURE"] = "SUCCESS",
    transaction_reference: Optional[str] = None,
    actor_user: Optional[User] = None,
) -> ReservationResponse:
    """
    Commits an active HELD reservation to CONFIRMED after running the local payment simulator.
    Uses consistent locking order: locks trip_seats first, then reservation.
    - Failed payment records a FAILED PaymentAttempt and returns HTTP 402 while keeping the hold active.
    - Late payment after hold expiry records REJECTED_EXPIRED, transitions hold to EXPIRED, releases
      inventory, and returns HTTP 410 Gone (never resurrects an expired hold).
    """
    # 1. Lookup reservation identifier
    stmt_find = select(Reservation).where(Reservation.reservation_reference == identifier.strip())
    try:
        r_uuid = uuid.UUID(identifier.strip())
        stmt_find = select(Reservation).where(
            (Reservation.reservation_reference == identifier.strip()) | (Reservation.id == r_uuid)
        )
    except ValueError:
        pass

    initial_res = session.execute(stmt_find).scalar_one_or_none()
    if not initial_res:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "RESERVATION_NOT_FOUND",
                "message": f"Reservation '{identifier}' was not found.",
                "details": {"identifier": identifier},
            },
        )

    # 2. Consistent Row-Lock Order (Part 7):
    # Step A: Lock trip_seats
    stmt_lock_seat = (
        select(TripSeat)
        .where(
            TripSeat.trip_id == initial_res.trip_id,
            TripSeat.seat_id == initial_res.seat_id,
        )
        .with_for_update()
    )
    trip_seat = session.execute(stmt_lock_seat).scalar_one()

    # Step B: Lock reservation row
    stmt_lock_res = (
        select(Reservation)
        .where(Reservation.id == initial_res.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    res = session.execute(stmt_lock_res).scalar_one()

    if actor_user is not None and res.user_id != actor_user.id and actor_user.role != "OPERATOR":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "RESERVATION_ACCESS_DENIED",
                "message": "You do not have permission to confirm another user's reservation.",
            },
        )

    db_now = session.execute(text("SELECT clock_timestamp()")).scalar()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)

    # 3. Check current status
    if res.status == "CONFIRMED":
        return get_reservation_by_ref(session, res.reservation_reference)

    if res.status != "HELD":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "INVALID_RESERVATION_STATE",
                "message": f"Reservation is in status {res.status} and cannot be confirmed.",
                "details": {"status": res.status, "reservationId": res.reservation_reference},
            },
        )

    # Do not confirm or release inventory if this reservation no longer owns it.
    if trip_seat.status != "HELD" or trip_seat.held_expires_at != res.hold_expiration_timestamp:
        raise HTTPException(status_code=409, detail={"code": "INVENTORY_STATE_MISMATCH", "message": "The reservation no longer owns this inventory hold."})

    # 4. Check hold expiration before accepting payment (late payment never resurrects an expired hold)
    if res.hold_expiration_timestamp and res.hold_expiration_timestamp < db_now:
        res.status = "EXPIRED"
        res.updated_at = db_now
        trip_seat.status = "AVAILABLE"
        trip_seat.held_expires_at = None
        trip_seat.version += 1
        trip_seat.updated_at = db_now

        sim_late = simulate_payment(
            reservation_reference=res.reservation_reference,
            amount=res.total_amount,
            currency=res.currency,
            payment_method=payment_method,
            outcome=payment_outcome,
            transaction_reference=transaction_reference,
        )
        session.add(
            PaymentAttempt(
                reservation_id=res.id,
                amount=res.total_amount,
                currency=res.currency,
                payment_method=payment_method,
                status="REJECTED_EXPIRED",
                provider_reference=sim_late.provider_reference,
                failure_reason="Hold expired before payment confirmation; late payment rejected.",
                created_at=db_now,
            )
        )
        session.add(
            OutboxEvent(
                event_type="RESERVATION_EXPIRED",
                aggregate_id=res.reservation_reference,
                payload={
                    "reservationId": res.reservation_reference,
                    "tripId": str(res.trip_id),
                    "seatId": str(res.seat_id),
                    "expiredAt": db_now.isoformat(),
                },
                processing_status="PENDING",
                created_at=db_now,
            )
        )

        session.commit()

        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={
                "code": "HOLD_EXPIRED",
                "message": "The 10-minute hold window lapsed; seat has been released back to available inventory.",
                "details": {"reservationId": res.reservation_reference, "expiredAt": res.hold_expiration_timestamp.isoformat()},
            },
        )

    # 5. Execute simulated payment
    sim = simulate_payment(
        reservation_reference=res.reservation_reference,
        amount=res.total_amount,
        currency=res.currency,
        payment_method=payment_method,
        outcome=payment_outcome,
        transaction_reference=transaction_reference,
    )

    if not sim.succeeded:
        session.add(
            PaymentAttempt(
                reservation_id=res.id,
                amount=res.total_amount,
                currency=res.currency,
                payment_method=payment_method,
                status="FAILED",
                provider_reference=sim.provider_reference,
                failure_reason=sim.failure_reason,
                created_at=db_now,
            )
        )
        session.add(
            OutboxEvent(
                event_type="PAYMENT_FAILED",
                aggregate_id=res.reservation_reference,
                payload={
                    "reservationId": res.reservation_reference,
                    "providerReference": sim.provider_reference,
                    "reason": sim.failure_reason,
                    "failedAt": db_now.isoformat(),
                },
                processing_status="PENDING",
                created_at=db_now,
            )
        )
        session.commit()

        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "PAYMENT_FAILED",
                "message": sim.failure_reason or "Simulated payment failed. The hold remains active until expiration.",
                "details": {
                    "reservationId": res.reservation_reference,
                    "providerReference": sim.provider_reference,
                    "retryable": True,
                },
            },
        )

    # 6. Promote to CONFIRMED
    session.add(
        PaymentAttempt(
            reservation_id=res.id,
            amount=res.total_amount,
            currency=res.currency,
            payment_method=payment_method,
            status="SUCCEEDED",
            provider_reference=sim.provider_reference,
            failure_reason=None,
            created_at=db_now,
        )
    )

    res.status = "CONFIRMED"
    res.confirmation_timestamp = db_now
    res.updated_at = db_now

    trip_seat.status = "BOOKED"
    trip_seat.held_expires_at = None
    trip_seat.version += 1
    trip_seat.updated_at = db_now

    # 7. Outbox Event
    outbox = OutboxEvent(
        event_type="RESERVATION_CONFIRMED",
        aggregate_id=res.reservation_reference,
        payload={
            "reservationId": res.reservation_reference,
            "tripId": str(res.trip_id),
            "seatId": str(res.seat_id),
            "totalFare": float(res.total_amount),
            "providerReference": sim.provider_reference,
            "confirmedAt": db_now.isoformat(),
        },
        processing_status="PENDING",
        created_at=db_now,
    )
    session.add(outbox)

    session.commit()

    return get_reservation_by_ref(session, res.reservation_reference)


def cancel_reservation(
    session: Session,
    identifier: str,
    actor_user: Optional[User] = None,
) -> Dict[str, Any]:
    """
    Cancels an active HELD reservation, releasing inventory back to AVAILABLE.
    Enforces consistent locking order and prevents silent cancellation of CONFIRMED tickets.
    """
    stmt_find = select(Reservation).where(Reservation.reservation_reference == identifier.strip())
    try:
        r_uuid = uuid.UUID(identifier.strip())
        stmt_find = select(Reservation).where(
            (Reservation.reservation_reference == identifier.strip()) | (Reservation.id == r_uuid)
        )
    except ValueError:
        pass

    initial_res = session.execute(stmt_find).scalar_one_or_none()
    if not initial_res:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "RESERVATION_NOT_FOUND",
                "message": f"Reservation '{identifier}' was not found.",
                "details": {"identifier": identifier},
            },
        )

    # Consistent locking order
    stmt_lock_seat = (
        select(TripSeat)
        .where(
            TripSeat.trip_id == initial_res.trip_id,
            TripSeat.seat_id == initial_res.seat_id,
        )
        .with_for_update()
    )
    trip_seat = session.execute(stmt_lock_seat).scalar_one()

    stmt_lock_res = (
        select(Reservation)
        .where(Reservation.id == initial_res.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    res = session.execute(stmt_lock_res).scalar_one()

    if actor_user is not None and res.user_id != actor_user.id and actor_user.role != "OPERATOR":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "RESERVATION_ACCESS_DENIED",
                "message": "You do not have permission to cancel another user's reservation.",
            },
        )

    db_now = session.execute(text("SELECT clock_timestamp()")).scalar()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)

    if res.status == "CONFIRMED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "CONFIRMED_RESERVATION_CANNOT_BE_RELEASED",
                "message": "Confirmed bookings cannot be cancelled via hold release API. Refund policy workflow required.",
                "details": {"reservationId": res.reservation_reference, "status": "CONFIRMED"},
            },
        )

    if res.status == "CANCELLED":
        return {"success": True, "message": "Reservation hold was already released."}

    if res.status != "HELD":
        raise HTTPException(status_code=409, detail={"code": "INVALID_RESERVATION_STATE", "message": "Only active holds can be released."})

    if trip_seat.status != "HELD" or trip_seat.held_expires_at != res.hold_expiration_timestamp:
        raise HTTPException(status_code=409, detail={"code": "INVENTORY_STATE_MISMATCH", "message": "The reservation no longer owns this inventory hold."})

    # Transition to CANCELLED
    res.status = "CANCELLED"
    res.cancellation_timestamp = db_now
    res.updated_at = db_now

    trip_seat.status = "AVAILABLE"
    trip_seat.held_expires_at = None
    trip_seat.version += 1
    trip_seat.updated_at = db_now

    outbox = OutboxEvent(
        event_type="RESERVATION_CANCELLED",
        aggregate_id=res.reservation_reference,
        payload={
            "reservationId": res.reservation_reference,
            "tripId": str(res.trip_id),
            "seatId": str(res.seat_id),
            "cancelledAt": db_now.isoformat(),
        },
        processing_status="PENDING",
        created_at=db_now,
    )
    session.add(outbox)

    session.commit()

    return {"success": True, "message": "Reservation hold released successfully"}
