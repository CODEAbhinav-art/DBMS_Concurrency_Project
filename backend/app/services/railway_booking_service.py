"""
Concurrency-Safe Segment-Level Railway Booking Engine.

Guarantees:
- Deterministic row-level locking on candidate `run_seats` (sorted by run_seat_id ASC)
  preventing deadlocks across concurrent single-seat and multi-passenger transactions.
- Lazy expiration of overdue HELD allocations prior to overlap evaluation so expired holds
  never block valid reservations under PostgreSQL's `excl_seat_allocation_no_overlap`.
- Atomic all-or-nothing allocation across multi-passenger PNRs.
- Scoped request-hash-aware idempotency and transactional outbox event emission.
"""
from datetime import datetime, timedelta
import secrets
from typing import Any, Dict, List, Optional, Sequence, Tuple
import uuid
from zoneinfo import ZoneInfo

import psycopg.errors
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models.booking import Booking, BookingPassenger, SeatAllocation
from app.db.models.coach import Coach
from app.db.models.coach_class import CoachClass
from app.db.models.idempotency import IdempotencyRecord
from app.db.models.outbox import OutboxEvent
from app.db.models.payment_attempt import PaymentAttempt
from app.db.models.seat import Seat
from app.db.models.station import Station
from app.db.models.train import Train, TrainRoute
from app.db.models.train_run import RunSeat, TrainRun, TrainRunStop
from app.db.models.user import User
from app.schemas.railway import (
    BookingDetailResponse,
    BookingPassengerResponse,
    BookingPaymentAttemptResponse,
    CancelBookingResponse,
    CreateBookingRequest,
    FareBreakdownResponse,
    PassengerInput,
)
from app.services.idempotency import check_idempotency_record, compute_request_hash
from app.services.railway_pricing import calculate_route_fare

IST = ZoneInfo("Asia/Kolkata")
HOLD_DURATION_MINUTES = 10


def _generate_pnr() -> str:
    # 10-character IRCTC-style numeric-prefixed PNR, e.g. SL4829104731
    digits = "".join(str(secrets.randbelow(10)) for _ in range(10))
    return f"SL{digits}"


def _generate_payment_ref() -> str:
    return f"PAY-{secrets.token_hex(6).upper()}"


def _intervals_overlap(a_from: int, a_to: int, b_from: int, b_to: int) -> bool:
    return a_from < b_to and b_from < a_to


def _preference_score(seat: Seat, pref: Optional[str]) -> int:
    if not pref or pref == "NONE":
        return 0
    bt = (seat.berth_type or "").upper()
    bc = (seat.berth_classification or "").upper()
    pos = (seat.position or "").upper()
    if pref in (bt, bc, pos):
        return 2
    # Reasonable railway preference affinities
    if pref == "LOWER" and bc == "WINDOW":
        return 1
    return 0


def _is_exclusion_violation(exc: BaseException) -> bool:
    orig = getattr(exc, "orig", exc)
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate == "23P01":
        return True
    return isinstance(orig, psycopg.errors.ExclusionViolation)


def _expire_overdue_allocations_for_seats(
    session: Session,
    *,
    run_seat_ids: Sequence[uuid.UUID],
    from_seq: int,
    to_seq: int,
    now: datetime,
) -> None:
    """
    Inside an active transaction (with candidate run_seats already locked), safely expire
    any overdue HELD allocations whose interval overlaps [from_seq, to_seq) so PostgreSQL's
    partial exclusion constraint does not reject legitimate new bookings.
    """
    if not run_seat_ids:
        return

    overdue_allocs = (
        session.execute(
            select(SeatAllocation)
            .where(
                SeatAllocation.run_seat_id.in_(run_seat_ids),
                SeatAllocation.status == "HELD",
                SeatAllocation.expires_at.is_not(None),
                SeatAllocation.expires_at <= now,
                SeatAllocation.from_stop_sequence < to_seq,
                SeatAllocation.to_stop_sequence > from_seq,
            )
            .order_by(SeatAllocation.booking_id.asc(), SeatAllocation.allocation_id.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    )
    if not overdue_allocs:
        return

    affected_booking_ids = sorted({a.booking_id for a in overdue_allocs})
    bookings = (
        session.execute(
            select(Booking)
            .where(Booking.booking_id.in_(affected_booking_ids), Booking.booking_status == "HELD")
            .order_by(Booking.booking_id.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    )
    booking_map = {b.booking_id: b for b in bookings}

    for b in bookings:
        # Expire every allocation under that overdue booking atomically
        b_allocs = (
            session.execute(
                select(SeatAllocation)
                .where(SeatAllocation.booking_id == b.booking_id, SeatAllocation.status == "HELD")
                .with_for_update()
            )
            .scalars()
            .all()
        )
        for alloc in b_allocs:
            alloc.status = "EXPIRED"
            alloc.updated_at = now
        b.booking_status = "EXPIRED"
        b.updated_at = now
        session.add(
            OutboxEvent(
                event_type="BOOKING_EXPIRED",
                aggregate_id=b.pnr,
                payload={"pnr": b.pnr, "bookingId": str(b.booking_id), "reason": "lazy_expiry"},
                processing_status="PENDING",
            )
        )

    # Defensive check for any allocation row not yet expired
    for alloc in overdue_allocs:
        if alloc.booking_id not in booking_map and alloc.status == "HELD":
            alloc.status = "EXPIRED"
            alloc.updated_at = now

    session.flush()


def build_booking_detail_response(session: Session, booking: Booking) -> BookingDetailResponse:
    run_row = session.execute(
        select(TrainRun, Train)
        .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
        .join(Train, Train.train_id == TrainRoute.train_id)
        .where(TrainRun.train_run_id == booking.train_run_id)
    ).first()
    assert run_row is not None
    train_run, train = run_row

    from_row = session.execute(
        select(TrainRunStop, Station)
        .join(Station, Station.station_id == TrainRunStop.station_id)
        .where(
            TrainRunStop.train_run_id == booking.train_run_id,
            TrainRunStop.stop_sequence == booking.from_stop_sequence,
        )
    ).first()
    to_row = session.execute(
        select(TrainRunStop, Station)
        .join(Station, Station.station_id == TrainRunStop.station_id)
        .where(
            TrainRunStop.train_run_id == booking.train_run_id,
            TrainRunStop.stop_sequence == booking.to_stop_sequence,
        )
    ).first()
    assert from_row and to_row
    from_stop, from_st = from_row
    to_stop, to_st = to_row

    coach_class = session.get(CoachClass, booking.class_id)
    assert coach_class is not None

    pax_rows = session.execute(
        select(BookingPassenger, SeatAllocation, RunSeat, Seat, Coach)
        .join(SeatAllocation, SeatAllocation.passenger_id == BookingPassenger.passenger_id)
        .join(RunSeat, RunSeat.run_seat_id == SeatAllocation.run_seat_id)
        .join(Seat, Seat.id == RunSeat.seat_id)
        .join(Coach, Coach.id == Seat.coach_id)
        .where(BookingPassenger.booking_id == booking.booking_id)
        .order_by(BookingPassenger.passenger_number.asc())
    ).all()

    passengers_out: List[BookingPassengerResponse] = []
    for pax, alloc, _rs, seat, coach in pax_rows:
        passengers_out.append(
            BookingPassengerResponse(
                passengerId=pax.passenger_id,
                passengerNumber=pax.passenger_number,
                passengerName=pax.passenger_name,
                age=pax.age,
                gender=pax.gender,  # type: ignore[arg-type]
                berthPreference=pax.berth_preference,
                runSeatId=alloc.run_seat_id,
                coachCode=coach.coach_code,
                seatNumber=seat.seat_number,
                berthType=seat.berth_type or seat.berth_classification,
                allocationStatus=alloc.status,  # type: ignore[arg-type]
            )
        )

    attempts = (
        session.execute(
            select(PaymentAttempt)
            .where(PaymentAttempt.booking_id == booking.booking_id)
            .order_by(PaymentAttempt.created_at.asc())
        )
        .scalars()
        .all()
    )
    attempts_out = [
        BookingPaymentAttemptResponse(
            id=a.id,
            amount=a.amount,
            currency=a.currency,
            paymentMethod=a.payment_method,
            status=a.status,
            providerReference=a.provider_reference,
            failureReason=a.failure_reason,
            createdAt=a.created_at.astimezone(IST),
        )
        for a in attempts
    ]

    dep_ist = from_stop.departure_at.astimezone(IST)
    arr_ist = to_stop.arrival_at.astimezone(IST)
    duration_minutes = int((to_stop.arrival_at - from_stop.departure_at).total_seconds() // 60)

    # Derive fare_per_km cleanly from booking snapshot or distance
    from app.services.railway_pricing import get_active_fare_rule

    rule = get_active_fare_rule(session, coach_class.class_id, train_run.service_date)

    return BookingDetailResponse(
        bookingId=booking.booking_id,
        pnr=booking.pnr,
        bookingStatus=booking.booking_status,  # type: ignore[arg-type]
        trainRunId=booking.train_run_id,
        trainNumber=train.train_number,
        trainName=train.train_name,
        trainType=train.train_type,
        serviceDate=train_run.service_date,
        fromStationCode=from_st.station_code,
        fromStationName=from_st.station_name,
        fromStopSequence=booking.from_stop_sequence,
        departureAt=dep_ist,
        toStationCode=to_st.station_code,
        toStationName=to_st.station_name,
        toStopSequence=booking.to_stop_sequence,
        arrivalAt=arr_ist,
        durationMinutes=duration_minutes,
        distanceKm=booking.distance_km,
        classCode=coach_class.class_code,
        className=coach_class.class_name,
        holdExpiresAt=booking.hold_expires_at.astimezone(IST) if booking.hold_expires_at else None,
        confirmedAt=booking.confirmed_at.astimezone(IST) if booking.confirmed_at else None,
        cancelledAt=booking.cancelled_at.astimezone(IST) if booking.cancelled_at else None,
        createdAt=booking.created_at.astimezone(IST),
        fareBreakdown=FareBreakdownResponse(
            distanceKm=booking.distance_km,
            classCode=coach_class.class_code,
            className=coach_class.class_name,
            baseFare=booking.base_fare,
            farePerKm=rule.fare_per_km,
            distanceCharge=booking.distance_charge,
            reservationCharge=booking.reservation_charge,
            serviceCharge=booking.service_charge,
            perPassengerFare=booking.per_passenger_fare,
            passengerCount=booking.passenger_count,
            totalAmount=booking.total_amount,
            currency=booking.currency,
        ),
        passengers=passengers_out,
        paymentAttempts=attempts_out,
        canCancel=booking.booking_status in ("HELD", "CONFIRMED"),
    )


def create_booking(
    session: Session,
    *,
    payload: CreateBookingRequest,
    current_user: User,
    idempotency_key: Optional[str] = None,
) -> Tuple[BookingDetailResponse, bool]:
    """
    Create a PNR booking and segment-level HELD seat_allocations atomically.
    Returns `(BookingDetailResponse, is_idempotent_replay)`.
    """
    req_hash = compute_request_hash(payload.model_dump(mode="json"))

    if idempotency_key:
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"booking:{current_user.id}:{idempotency_key}"},
        )
        stored_payload = check_idempotency_record(session, current_user.id, idempotency_key, req_hash)
        if stored_payload is not None:
            return BookingDetailResponse.model_validate(stored_payload), True

    # 1. Validate train run & active status
    run_row = session.execute(
        select(TrainRun, Train)
        .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
        .join(Train, Train.train_id == TrainRoute.train_id)
        .where(TrainRun.train_run_id == payload.trainRunId)
    ).first()
    if not run_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TRAIN_RUN_NOT_FOUND", "message": "Requested train run not found."},
        )
    train_run, train = run_row
    if train_run.status not in ("SCHEDULED", "ACTIVE"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "TRAIN_RUN_NOT_BOOKABLE", "message": f"Train run status is {train_run.status}."},
        )

    # 2. Validate from/to stops on this run
    if payload.fromStationCode == payload.toStationCode:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "IDENTICAL_STATIONS", "message": "Origin and destination stations must differ."},
        )
    from_st = session.execute(select(Station).where(Station.station_code == payload.fromStationCode)).scalar_one_or_none()
    to_st = session.execute(select(Station).where(Station.station_code == payload.toStationCode)).scalar_one_or_none()
    if not from_st or not to_st:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "STATION_NOT_FOUND", "message": "Origin or destination station not found."},
        )

    from_stop = session.execute(
        select(TrainRunStop).where(
            TrainRunStop.train_run_id == train_run.train_run_id,
            TrainRunStop.station_id == from_st.station_id,
        )
    ).scalar_one_or_none()
    to_stop = session.execute(
        select(TrainRunStop).where(
            TrainRunStop.train_run_id == train_run.train_run_id,
            TrainRunStop.station_id == to_st.station_id,
        )
    ).scalar_one_or_none()
    if not from_stop or not to_stop or from_stop.stop_sequence >= to_stop.stop_sequence:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_ROUTE_SEGMENT",
                "message": "Boarding stop must precede alighting stop on the selected train run.",
            },
        )

    # 3. Validate class & fare
    coach_class = session.execute(
        select(CoachClass).where(CoachClass.class_code == payload.classCode)
    ).scalar_one_or_none()
    if not coach_class:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CLASS_NOT_FOUND", "message": f"Class {payload.classCode} does not exist."},
        )

    distance_km = to_stop.distance_from_origin - from_stop.distance_from_origin
    quote = calculate_route_fare(
        session,
        class_id=coach_class.class_id,
        distance_km=distance_km,
        passenger_count=len(payload.passengers),
        on_date=train_run.service_date,
    )

    # 4. Lock candidate RunSeat rows deterministically in run_seat_id ASC order
    if payload.preferredRunSeatIds is not None and len(payload.preferredRunSeatIds) > 0:
        if len(payload.preferredRunSeatIds) != len(payload.passengers):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "SEAT_PASSENGER_COUNT_MISMATCH",
                    "message": "Number of selected seats must match passenger count.",
                },
            )
        if len(set(payload.preferredRunSeatIds)) != len(payload.preferredRunSeatIds):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "DUPLICATE_SEAT_SELECTION",
                    "message": "Duplicate seats selected for the same booking.",
                },
            )

        sorted_req_ids = sorted(payload.preferredRunSeatIds)
        locked_rows = session.execute(
            select(RunSeat, Seat, Coach)
            .join(Seat, Seat.id == RunSeat.seat_id)
            .join(Coach, Coach.id == Seat.coach_id)
            .where(
                RunSeat.train_run_id == train_run.train_run_id,
                RunSeat.run_seat_id.in_(sorted_req_ids),
                Coach.train_id == train.train_id,
                Coach.class_id == coach_class.class_id,
            )
            .order_by(RunSeat.run_seat_id.asc())
            .with_for_update(of=RunSeat)
        ).all()

        if len(locked_rows) != len(sorted_req_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "RUN_SEAT_NOT_FOUND",
                    "message": "One or more selected seats do not belong to this train run and travel class.",
                },
            )
        disabled = [f"{coach.coach_code}-{seat.seat_number}" for rs, seat, coach in locked_rows if not rs.is_enabled]
        if disabled:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "SEAT_DISABLED",
                    "message": f"Seat(s) {', '.join(disabled)} are currently disabled for maintenance.",
                },
            )
    else:
        locked_rows = session.execute(
            select(RunSeat, Seat, Coach)
            .join(Seat, Seat.id == RunSeat.seat_id)
            .join(Coach, Coach.id == Seat.coach_id)
            .where(
                RunSeat.train_run_id == train_run.train_run_id,
                RunSeat.is_enabled.is_(True),
                Coach.train_id == train.train_id,
                Coach.class_id == coach_class.class_id,
            )
            .order_by(RunSeat.run_seat_id.asc())
            .with_for_update(of=RunSeat)
        ).all()

    now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    locked_seat_ids = [rs.run_seat_id for rs, _s, _c in locked_rows]

    # 5. Lazily expire any overlapping overdue HELD allocations under lock
    _expire_overdue_allocations_for_seats(
        session,
        run_seat_ids=locked_seat_ids,
        from_seq=from_stop.stop_sequence,
        to_seq=to_stop.stop_sequence,
        now=now,
    )

    # 6. Identify run_seat_ids with overlapping HELD or CONFIRMED allocations
    overlapping_ids = set(
        session.execute(
            select(SeatAllocation.run_seat_id).where(
                SeatAllocation.run_seat_id.in_(locked_seat_ids) if locked_seat_ids else text("false"),
                SeatAllocation.status.in_(["HELD", "CONFIRMED"]),
                SeatAllocation.from_stop_sequence < to_stop.stop_sequence,
                SeatAllocation.to_stop_sequence > from_stop.stop_sequence,
            )
        )
        .scalars()
        .all()
    )

    # 7. Select seats cleanly
    selected_triples: List[Tuple[RunSeat, Seat, Coach]] = []
    if payload.preferredRunSeatIds is not None and len(payload.preferredRunSeatIds) > 0:
        row_by_id = {rs.run_seat_id: (rs, seat, coach) for rs, seat, coach in locked_rows}
        conflicts = [
            f"{row_by_id[rid][2].coach_code}-{row_by_id[rid][1].seat_number}"
            for rid in payload.preferredRunSeatIds
            if rid in overlapping_ids
        ]
        if conflicts:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "SEAT_SEGMENT_CONFLICT",
                    "message": (
                        f"Seat(s) {', '.join(conflicts)} already have an active hold or booking "
                        f"overlapping segment {from_st.station_code} -> {to_st.station_code}."
                    ),
                },
            )
        selected_triples = [row_by_id[rid] for rid in payload.preferredRunSeatIds]
    else:
        available_pool = [
            (rs, seat, coach)
            for rs, seat, coach in locked_rows
            if rs.run_seat_id not in overlapping_ids
        ]
        # Order pool deterministically by coach position & seat order
        available_pool.sort(key=lambda t: (t[2].coach_position or 1, t[1].row_number, t[1].column_code))
        if len(available_pool) < len(payload.passengers):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "INSUFFICIENT_SEGMENT_SEATS",
                    "message": (
                        f"Requested {len(payload.passengers)} seat(s) in {coach_class.class_code}, "
                        f"but only {len(available_pool)} seat(s) are free on segment "
                        f"{from_st.station_code} -> {to_st.station_code}."
                    ),
                },
            )

        remaining = list(available_pool)
        for pax_in in payload.passengers:
            # Prefer berth preference, breaking ties by keeping coach continuity / lowest position
            best_idx = 0
            best_key = (-_preference_score(remaining[0][1], pax_in.berthPreference), remaining[0][2].coach_position or 1, remaining[0][1].row_number)
            for idx in range(1, len(remaining)):
                cand = remaining[idx]
                cand_key = (-_preference_score(cand[1], pax_in.berthPreference), cand[2].coach_position or 1, cand[1].row_number)
                if cand_key < best_key:
                    best_key = cand_key
                    best_idx = idx
            selected_triples.append(remaining.pop(best_idx))

    # 8. Insert Booking, Passengers, SeatAllocations, OutboxEvent, and IdempotencyRecord
    hold_expires = now + timedelta(minutes=HOLD_DURATION_MINUTES)
    pnr = _generate_pnr()
    booking = Booking(
        pnr=pnr,
        user_id=current_user.id,
        train_run_id=train_run.train_run_id,
        class_id=coach_class.class_id,
        from_stop_sequence=from_stop.stop_sequence,
        to_stop_sequence=to_stop.stop_sequence,
        booking_status="HELD",
        hold_expires_at=hold_expires,
        distance_km=quote.distance_km,
        base_fare=quote.base_fare,
        distance_charge=quote.distance_charge,
        reservation_charge=quote.reservation_charge,
        service_charge=quote.service_charge,
        per_passenger_fare=quote.per_passenger_fare,
        passenger_count=len(payload.passengers),
        total_amount=quote.total_amount,
        currency=quote.currency,
    )
    session.add(booking)
    session.flush()

    try:
        for idx, (pax_in, (rs, seat, coach)) in enumerate(zip(payload.passengers, selected_triples), start=1):
            pax = BookingPassenger(
                booking_id=booking.booking_id,
                passenger_number=idx,
                passenger_name=pax_in.fullName,
                age=pax_in.age,
                gender=pax_in.gender,
                berth_preference=pax_in.berthPreference,
            )
            session.add(pax)
            session.flush()

            session.add(
                SeatAllocation(
                    booking_id=booking.booking_id,
                    passenger_id=pax.passenger_id,
                    train_run_id=train_run.train_run_id,
                    run_seat_id=rs.run_seat_id,
                    from_stop_sequence=from_stop.stop_sequence,
                    to_stop_sequence=to_stop.stop_sequence,
                    status="HELD",
                    expires_at=hold_expires,
                )
            )
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if _is_exclusion_violation(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "SEAT_SEGMENT_CONFLICT",
                    "message": "Concurrent request claimed an overlapping segment on one of the selected seats.",
                },
            )
        raise

    session.add(
        OutboxEvent(
            event_type="BOOKING_HELD",
            aggregate_id=pnr,
            payload={
                "pnr": pnr,
                "bookingId": str(booking.booking_id),
                "userId": str(current_user.id),
                "trainRunId": str(train_run.train_run_id),
                "fromStop": from_stop.stop_sequence,
                "toStop": to_stop.stop_sequence,
                "seatCount": len(selected_triples),
                "expiresAt": hold_expires.isoformat(),
            },
            processing_status="PENDING",
        )
    )

    response = build_booking_detail_response(session, booking)

    if idempotency_key:
        idem = IdempotencyRecord(
            user_id=current_user.id,
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            processing_status="SUCCEEDED",
            stored_response=response.model_dump(mode="json"),
            booking_id=booking.booking_id,
        )
        session.add(idem)

    session.commit()
    return response, False


def _load_booking_for_user(session: Session, pnr: str, current_user: User, *, for_update: bool = False) -> Booking:
    stmt = select(Booking).where(Booking.pnr == pnr.strip().upper())
    if for_update:
        stmt = stmt.with_for_update()
    booking = session.execute(stmt).scalar_one_or_none()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BOOKING_NOT_FOUND", "message": f"PNR '{pnr}' not found."},
        )
    if current_user.role not in ("OPERATOR", "ADMIN") and booking.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "You do not have permission to access this PNR."},
        )
    return booking


def get_booking_by_pnr(session: Session, *, pnr: str, current_user: User) -> BookingDetailResponse:
    booking = _load_booking_for_user(session, pnr, current_user, for_update=False)
    return build_booking_detail_response(session, booking)


def list_bookings_for_user(
    session: Session,
    *,
    current_user: User,
    status_filter: Optional[str] = None,
    scope_all: bool = False,
) -> List[BookingDetailResponse]:
    stmt = select(Booking).order_by(Booking.created_at.desc())
    if not (current_user.role in ("OPERATOR", "ADMIN") and scope_all):
        stmt = stmt.where(Booking.user_id == current_user.id)
    if status_filter and status_filter.upper() != "ALL":
        stmt = stmt.where(Booking.booking_status == status_filter.upper())
    rows = session.execute(stmt.limit(50)).scalars().all()
    return [build_booking_detail_response(session, b) for b in rows]


def confirm_booking(
    session: Session,
    *,
    pnr: str,
    current_user: User,
    payment_method: str,
    simulated_outcome: str,
) -> BookingDetailResponse:
    booking = _load_booking_for_user(session, pnr, current_user, for_update=True)
    allocs = (
        session.execute(
            select(SeatAllocation)
            .where(SeatAllocation.booking_id == booking.booking_id)
            .order_by(SeatAllocation.allocation_id.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    )
    now = session.execute(text("SELECT clock_timestamp()")).scalar_one()

    if booking.booking_status == "CONFIRMED":
        return build_booking_detail_response(session, booking)

    if booking.booking_status == "CANCELLED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "BOOKING_CANCELLED", "message": f"PNR {booking.pnr} was cancelled and cannot be confirmed."},
        )

    is_overdue = (
        booking.booking_status == "EXPIRED"
        or (booking.hold_expires_at is not None and booking.hold_expires_at <= now)
    )
    if is_overdue:
        if booking.booking_status == "HELD":
            booking.booking_status = "EXPIRED"
            booking.updated_at = now
            for a in allocs:
                if a.status == "HELD":
                    a.status = "EXPIRED"
                    a.updated_at = now
            session.add(
                OutboxEvent(
                    event_type="BOOKING_EXPIRED",
                    aggregate_id=booking.pnr,
                    payload={"pnr": booking.pnr, "reason": "late_payment_rejection"},
                    processing_status="PENDING",
                )
            )
        session.add(
            PaymentAttempt(
                booking_id=booking.booking_id,
                amount=booking.total_amount,
                currency=booking.currency,
                payment_method=payment_method,
                status="REJECTED_EXPIRED",
                provider_reference=_generate_payment_ref(),
                failure_reason="Hold expired before payment settlement.",
            )
        )
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={
                "code": "HOLD_EXPIRED",
                "message": f"Hold for PNR {booking.pnr} expired before payment confirmation. Segment released.",
            },
        )

    if simulated_outcome == "FAILURE":
        session.add(
            PaymentAttempt(
                booking_id=booking.booking_id,
                amount=booking.total_amount,
                currency=booking.currency,
                payment_method=payment_method,
                status="FAILED",
                provider_reference=_generate_payment_ref(),
                failure_reason="Simulated bank/UPI authorization declined. Hold remains active.",
            )
        )
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "PAYMENT_FAILED",
                "message": "Simulated payment authorization declined. Your 10-minute hold remains active—retry before timer expiry.",
            },
        )

    # Confirm booking and every allocation atomically
    booking.booking_status = "CONFIRMED"
    booking.confirmed_at = now
    booking.hold_expires_at = None
    booking.updated_at = now

    for a in allocs:
        a.status = "CONFIRMED"
        a.expires_at = None
        a.updated_at = now

    session.add(
        PaymentAttempt(
            booking_id=booking.booking_id,
            amount=booking.total_amount,
            currency=booking.currency,
            payment_method=payment_method,
            status="SUCCEEDED",
            provider_reference=_generate_payment_ref(),
        )
    )
    session.add(
        OutboxEvent(
            event_type="BOOKING_CONFIRMED",
            aggregate_id=booking.pnr,
            payload={
                "pnr": booking.pnr,
                "bookingId": str(booking.booking_id),
                "totalAmount": str(booking.total_amount),
                "confirmedAt": now.isoformat(),
            },
            processing_status="PENDING",
        )
    )
    session.commit()
    return build_booking_detail_response(session, booking)


def cancel_booking(
    session: Session,
    *,
    pnr: str,
    current_user: User,
) -> CancelBookingResponse:
    booking = _load_booking_for_user(session, pnr, current_user, for_update=True)
    allocs = (
        session.execute(
            select(SeatAllocation)
            .where(SeatAllocation.booking_id == booking.booking_id)
            .order_by(SeatAllocation.allocation_id.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    )
    now = session.execute(text("SELECT clock_timestamp()")).scalar_one()

    if booking.booking_status == "CANCELLED":
        return CancelBookingResponse(
            success=True,
            pnr=booking.pnr,
            bookingStatus="CANCELLED",
            releasedAllocations=0,
            message=f"PNR {booking.pnr} is already cancelled.",
        )

    if booking.booking_status == "EXPIRED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "BOOKING_ALREADY_EXPIRED", "message": f"PNR {booking.pnr} has already expired."},
        )

    if booking.booking_status == "HELD" and booking.hold_expires_at is not None and booking.hold_expires_at <= now:
        booking.booking_status = "EXPIRED"
        booking.updated_at = now
        for a in allocs:
            if a.status == "HELD":
                a.status = "EXPIRED"
                a.updated_at = now
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"code": "HOLD_EXPIRED", "message": f"Hold for PNR {booking.pnr} expired before cancellation."},
        )

    released = 0
    for a in allocs:
        if a.status in ("HELD", "CONFIRMED"):
            a.status = "CANCELLED"
            a.expires_at = None
            a.updated_at = now
            released += 1

    booking.booking_status = "CANCELLED"
    booking.cancelled_at = now
    booking.hold_expires_at = None
    booking.updated_at = now

    session.add(
        OutboxEvent(
            event_type="BOOKING_CANCELLED",
            aggregate_id=booking.pnr,
            payload={"pnr": booking.pnr, "releasedAllocations": released},
            processing_status="PENDING",
        )
    )
    session.commit()
    return CancelBookingResponse(
        success=True,
        pnr=booking.pnr,
        bookingStatus="CANCELLED",
        releasedAllocations=released,
        message=f"PNR {booking.pnr} cancelled cleanly. {released} segment allocation(s) released.",
    )
