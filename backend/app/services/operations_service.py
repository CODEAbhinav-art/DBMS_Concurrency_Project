from datetime import timezone
import uuid
from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models.booking import Booking, SeatAllocation
from app.db.models.coach import Coach
from app.db.models.outbox import OutboxEvent
from app.db.models.payment_attempt import PaymentAttempt
from app.db.models.reservation import Reservation
from app.db.models.seat import Seat
from app.db.models.train import Train, TrainRoute
from app.db.models.train_run import RunSeat, TrainRun
from app.db.models.trip import Trip
from app.db.models.trip_seat import TripSeat
from app.db.models.user import User
from app.schemas.operations import (
    HoldQueueItemSchema,
    InvariantReportSchema,
    InventorySummarySchema,
    OperationsOverviewResponse,
    OutboxEventItemSchema,
    OutboxSummarySchema,
    PaymentAttemptItemSchema,
    PaymentSummarySchema,
    ReservationSummarySchema,
    RunSeatMaintenanceResponse,
    SeatMaintenanceUpdateResponse,
)


def compute_invariants(session: Session) -> InvariantReportSchema:
    """Execute live PostgreSQL invariant verification queries."""
    dup_active = session.execute(
        text(
            """
            SELECT COUNT(*) FROM (
                SELECT trip_id, seat_id
                FROM reservations
                WHERE status IN ('HELD', 'CONFIRMED')
                GROUP BY trip_id, seat_id
                HAVING COUNT(*) > 1
            ) dup
            """
        )
    ).scalar_one()

    active_vs_available = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM reservations r
            JOIN trip_seats ts
              ON ts.trip_id = r.trip_id AND ts.seat_id = r.seat_id
            WHERE r.status IN ('HELD', 'CONFIRMED')
              AND ts.status = 'AVAILABLE'
            """
        )
    ).scalar_one()

    held_mismatch = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM reservations r
            JOIN trip_seats ts
              ON ts.trip_id = r.trip_id AND ts.seat_id = r.seat_id
            WHERE r.status = 'HELD'
              AND (ts.status <> 'HELD' OR ts.held_expires_at IS DISTINCT FROM r.hold_expiration_timestamp)
            """
        )
    ).scalar_one()

    confirmed_mismatch = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM reservations r
            JOIN trip_seats ts
              ON ts.trip_id = r.trip_id AND ts.seat_id = r.seat_id
            WHERE r.status = 'CONFIRMED'
              AND ts.status <> 'BOOKED'
            """
        )
    ).scalar_one()

    orphan_inventory = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM trip_seats ts
            LEFT JOIN reservations r
              ON r.trip_id = ts.trip_id
             AND r.seat_id = ts.seat_id
             AND r.status IN ('HELD', 'CONFIRMED')
            WHERE ts.status IN ('HELD', 'BOOKED')
              AND r.id IS NULL
            """
        )
    ).scalar_one()

    overdue_holds = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM reservations
            WHERE status = 'HELD'
              AND hold_expiration_timestamp <= clock_timestamp()
            """
        )
    ).scalar_one()

    overlapping_allocs = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM seat_allocations a
            JOIN seat_allocations b
              ON a.run_seat_id = b.run_seat_id
             AND a.allocation_id < b.allocation_id
             AND a.status IN ('HELD', 'CONFIRMED')
             AND b.status IN ('HELD', 'CONFIRMED')
             AND a.from_stop_sequence < b.to_stop_sequence
             AND b.from_stop_sequence < a.to_stop_sequence
            """
        )
    ).scalar_one()

    booking_alloc_mismatch = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM seat_allocations sa
            JOIN bookings b ON b.booking_id = sa.booking_id
            WHERE sa.status <> b.booking_status
               OR sa.train_run_id <> b.train_run_id
               OR sa.from_stop_sequence <> b.from_stop_sequence
               OR sa.to_stop_sequence <> b.to_stop_sequence
            """
        )
    ).scalar_one()

    overdue_booking_holds = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM bookings
            WHERE booking_status = 'HELD'
              AND hold_expires_at <= clock_timestamp()
            """
        )
    ).scalar_one()

    violations = (
        int(dup_active)
        + int(active_vs_available)
        + int(held_mismatch)
        + int(confirmed_mismatch)
        + int(orphan_inventory)
        + int(overlapping_allocs)
        + int(booking_alloc_mismatch)
    )

    return InvariantReportSchema(
        duplicateActiveReservations=int(dup_active),
        activeReservationWithAvailableInventory=int(active_vs_available),
        heldInventoryMismatch=int(held_mismatch),
        confirmedInventoryMismatch=int(confirmed_mismatch),
        orphanHeldOrBookedInventory=int(orphan_inventory),
        overdueHoldsPendingExpiry=int(overdue_holds),
        overlappingSegmentAllocations=int(overlapping_allocs),
        bookingAllocationStatusMismatch=int(booking_alloc_mismatch),
        overdueBookingHoldsPendingExpiry=int(overdue_booking_holds),
        isHealthy=(violations == 0),
    )


def get_operations_overview(session: Session) -> OperationsOverviewResponse:
    """Query live operational metrics, queues, outbox, payments, and DB invariants."""
    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)

    inv_counts = dict(
        session.execute(select(TripSeat.status, func.count(TripSeat.id)).group_by(TripSeat.status)).all()
    )
    inv_total = sum(inv_counts.values())

    res_counts = dict(
        session.execute(select(Reservation.status, func.count(Reservation.id)).group_by(Reservation.status)).all()
    )
    res_total = sum(res_counts.values())

    pay_counts = dict(
        session.execute(select(PaymentAttempt.status, func.count(PaymentAttempt.id)).group_by(PaymentAttempt.status)).all()
    )
    pay_total = sum(pay_counts.values())

    outbox_counts = dict(
        session.execute(
            select(OutboxEvent.processing_status, func.count(OutboxEvent.id)).group_by(OutboxEvent.processing_status)
        ).all()
    )
    outbox_total = sum(outbox_counts.values())

    # Active and overdue HELD queue
    hold_rows = session.execute(
        select(Reservation, User, Trip, Seat, Coach.coach_code)
        .join(User, Reservation.user_id == User.id)
        .join(Trip, Reservation.trip_id == Trip.id)
        .join(Seat, Reservation.seat_id == Seat.id)
        .join(Coach, Seat.coach_id == Coach.id)
        .where(Reservation.status == "HELD")
        .order_by(Reservation.hold_expiration_timestamp.asc())
        .limit(20)
    ).all()

    hold_queue = []
    for res, user, trip, seat, coach_code in hold_rows:
        exp = res.hold_expiration_timestamp
        sec_rem = int((exp - db_now).total_seconds()) if exp else 0
        hold_queue.append(
            HoldQueueItemSchema(
                reservationReference=res.reservation_reference,
                passengerName=user.full_name,
                passengerEmail=user.email,
                trainNumber=trip.train_number,
                coachCode=coach_code,
                seatNumber=seat.seat_number,
                holdExpiresAt=exp.isoformat() if exp else None,
                secondsRemaining=sec_rem,
                isOverdue=(sec_rem <= 0),
            )
        )

    outbox_rows = (
        session.execute(select(OutboxEvent).order_by(OutboxEvent.created_at.desc()).limit(15)).scalars().all()
    )
    recent_outbox = [
        OutboxEventItemSchema(
            id=str(ev.id),
            eventType=ev.event_type,
            aggregateId=ev.aggregate_id,
            processingStatus=ev.processing_status,
            retryCount=ev.retry_count,
            createdAt=ev.created_at.isoformat(),
            processedAt=ev.processed_at.isoformat() if ev.processed_at else None,
        )
        for ev in outbox_rows
    ]

    pay_rows = session.execute(
        select(PaymentAttempt, Reservation.reservation_reference, Booking.pnr)
        .outerjoin(Reservation, PaymentAttempt.reservation_id == Reservation.id)
        .outerjoin(Booking, PaymentAttempt.booking_id == Booking.booking_id)
        .order_by(PaymentAttempt.created_at.desc())
        .limit(15)
    ).all()
    recent_payments = [
        PaymentAttemptItemSchema(
            id=str(pa.id),
            reservationReference=pnr or ref or "UNKNOWN",
            amount=float(pa.amount),
            currency=pa.currency,
            paymentMethod=pa.payment_method,
            status=pa.status,
            providerReference=pa.provider_reference,
            failureReason=pa.failure_reason,
            createdAt=pa.created_at.isoformat(),
        )
        for pa, ref, pnr in pay_rows
    ]

    booking_counts = dict(
        session.execute(
            select(Booking.booking_status, func.count(Booking.booking_id)).group_by(Booking.booking_status)
        ).all()
    )
    booking_total = sum(booking_counts.values())
    active_seg_allocs = session.execute(
        select(func.count(SeatAllocation.allocation_id)).where(SeatAllocation.status.in_(["HELD", "CONFIRMED"]))
    ).scalar_one()

    booking_holds = session.execute(
        select(Booking, User, Train)
        .join(User, Booking.user_id == User.id)
        .join(TrainRun, Booking.train_run_id == TrainRun.train_run_id)
        .join(TrainRoute, TrainRun.route_id == TrainRoute.route_id)
        .join(Train, TrainRoute.train_id == Train.train_id)
        .where(Booking.booking_status == "HELD")
        .order_by(Booking.hold_expires_at.asc())
        .limit(15)
    ).all()
    for bk, user, train in booking_holds:
        exp = bk.hold_expires_at
        sec_rem = int((exp - db_now).total_seconds()) if exp else 0
        hold_queue.append(
            HoldQueueItemSchema(
                reservationReference=bk.pnr,
                passengerName=user.full_name,
                passengerEmail=user.email,
                trainNumber=train.train_number,
                coachCode=f"seg[{bk.from_stop_sequence},{bk.to_stop_sequence})",
                seatNumber=f"{bk.passenger_count} pax",
                holdExpiresAt=exp.isoformat() if exp else None,
                secondsRemaining=sec_rem,
                isOverdue=(sec_rem <= 0),
            )
        )

    return OperationsOverviewResponse(
        inventorySummary=InventorySummarySchema(
            total=inv_total,
            available=inv_counts.get("AVAILABLE", 0),
            held=inv_counts.get("HELD", 0),
            booked=inv_counts.get("BOOKED", 0),
            disabled=inv_counts.get("DISABLED", 0),
        ),
        reservationSummary=ReservationSummarySchema(
            total=res_total,
            held=res_counts.get("HELD", 0),
            confirmed=res_counts.get("CONFIRMED", 0),
            expired=res_counts.get("EXPIRED", 0),
            cancelled=res_counts.get("CANCELLED", 0),
        ),
        bookingSummary=ReservationSummarySchema(
            total=booking_total,
            held=booking_counts.get("HELD", 0),
            confirmed=booking_counts.get("CONFIRMED", 0),
            expired=booking_counts.get("EXPIRED", 0),
            cancelled=booking_counts.get("CANCELLED", 0),
        ),
        activeSegmentAllocations=int(active_seg_allocs),
        paymentSummary=PaymentSummarySchema(
            total=pay_total,
            succeeded=pay_counts.get("SUCCEEDED", 0),
            failed=pay_counts.get("FAILED", 0),
            rejectedExpired=pay_counts.get("REJECTED_EXPIRED", 0),
        ),
        outboxSummary=OutboxSummarySchema(
            total=outbox_total,
            pending=outbox_counts.get("PENDING", 0),
            processing=outbox_counts.get("PROCESSING", 0),
            published=outbox_counts.get("PUBLISHED", 0),
            failed=outbox_counts.get("FAILED", 0),
        ),
        invariants=compute_invariants(session),
        holdQueue=hold_queue,
        recentOutboxEvents=recent_outbox,
        recentPaymentAttempts=recent_payments,
    )


def update_seat_maintenance_status(
    session: Session,
    trip_id: str,
    seat_id: str,
    target_status: str,
) -> SeatMaintenanceUpdateResponse:
    """
    Safely toggle an AVAILABLE seat to DISABLED for maintenance (or re-enable DISABLED -> AVAILABLE).
    Refuses to alter HELD or BOOKED seats so active reservations cannot be corrupted.
    """
    try:
        t_uuid = uuid.UUID(trip_id)
        s_uuid = uuid.UUID(seat_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_ERROR", "message": "Invalid tripId or seatId UUID."},
        )

    trip_seat = session.execute(
        select(TripSeat)
        .where(TripSeat.trip_id == t_uuid, TripSeat.seat_id == s_uuid)
        .with_for_update()
    ).scalar_one_or_none()

    if not trip_seat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SEAT_NOT_FOUND", "message": "Trip seat inventory record not found."},
        )

    if trip_seat.status in ("HELD", "BOOKED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "SEAT_IN_USE",
                "message": f"Cannot alter maintenance status while seat is {trip_seat.status}.",
            },
        )

    seat = session.execute(select(Seat).where(Seat.id == s_uuid)).scalar_one()
    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()

    trip_seat.status = target_status
    trip_seat.version += 1
    trip_seat.updated_at = db_now
    session.commit()

    action_word = "disabled for maintenance" if target_status == "DISABLED" else "restored to available inventory"
    return SeatMaintenanceUpdateResponse(
        tripId=str(t_uuid),
        seatId=str(s_uuid),
        seatNumber=seat.seat_number,
        status=trip_seat.status,
        message=f"Seat {seat.seat_number} {action_word}.",
    )


def update_run_seat_maintenance(
    session: Session,
    run_seat_id: str,
    is_enabled: bool,
) -> RunSeatMaintenanceResponse:
    """Safely enable or disable a RunSeat for maintenance if no active segment allocation exists."""
    try:
        rs_uuid = uuid.UUID(run_seat_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_ERROR", "message": "Invalid runSeatId UUID."},
        )

    rs = session.execute(
        select(RunSeat).where(RunSeat.run_seat_id == rs_uuid).with_for_update()
    ).scalar_one_or_none()
    if not rs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_SEAT_NOT_FOUND", "message": "Run seat record not found."},
        )

    if not is_enabled:
        active_cnt = session.execute(
            select(func.count(SeatAllocation.allocation_id)).where(
                SeatAllocation.run_seat_id == rs.run_seat_id,
                SeatAllocation.status.in_(["HELD", "CONFIRMED"]),
            )
        ).scalar_one()
        if active_cnt > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "RUN_SEAT_IN_USE",
                    "message": "Cannot disable a seat with active HELD or CONFIRMED segment allocations.",
                },
            )

    seat = session.get(Seat, rs.seat_id)
    rs.is_enabled = is_enabled
    session.commit()
    return RunSeatMaintenanceResponse(
        runSeatId=str(rs.run_seat_id),
        seatNumber=seat.seat_number if seat else "UNKNOWN",
        isEnabled=rs.is_enabled,
        message=f"Seat {seat.seat_number if seat else rs.run_seat_id} {'enabled' if rs.is_enabled else 'disabled'}.",
    )
