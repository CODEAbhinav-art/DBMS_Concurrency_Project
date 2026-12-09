"""
Hold Expiry Background Worker.

Safely scans expired HELD reservations in small batches using
SELECT ... FOR UPDATE SKIP LOCKED and canonical lock ordering
(trip_seats first, then reservations) so concurrent confirm/cancel
requests never suffer races, lost updates, or deadlocks.
"""
import argparse
import logging
import time
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.db.session import SessionLocal
from app.db.models.booking import Booking, SeatAllocation
from app.db.models.trip_seat import TripSeat
from app.db.models.reservation import Reservation
from app.db.models.outbox import OutboxEvent

log = logging.getLogger(__name__)


def expire_batch(session_factory: sessionmaker = SessionLocal, limit: int = 50) -> int:
    """
    Find up to `limit` expired HELD inventory/reservation pairs and atomically
    transition them to EXPIRED + AVAILABLE + OutboxEvent.

    Safe for repeated or concurrent execution:
    - Uses FOR UPDATE SKIP LOCKED on trip_seats.
    - Re-checks reservation state and ownership after locking.
    - Never releases inventory belonging to a different or newer reservation.
    - Never expires a CONFIRMED reservation.
    """
    session = session_factory()
    try:
        now = session.execute(text("SELECT clock_timestamp()")).scalar_one()

        seats = (
            session.execute(
                select(TripSeat)
                .join(
                    Reservation,
                    (Reservation.trip_id == TripSeat.trip_id)
                    & (Reservation.seat_id == TripSeat.seat_id),
                )
                .where(
                    TripSeat.status == "HELD",
                    TripSeat.held_expires_at <= now,
                    Reservation.status == "HELD",
                    Reservation.hold_expiration_timestamp == TripSeat.held_expires_at,
                )
                .order_by(TripSeat.held_expires_at.asc(), TripSeat.id.asc())
                .limit(limit)
                .with_for_update(skip_locked=True, of=TripSeat)
            )
            .scalars()
            .all()
        )

        expired = 0
        for seat in seats:
            # Canonical lock order: trip_seats already locked above, now lock reservation
            reservation = (
                session.execute(
                    select(Reservation)
                    .where(
                        Reservation.trip_id == seat.trip_id,
                        Reservation.seat_id == seat.seat_id,
                        Reservation.status == "HELD",
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                .scalar_one_or_none()
            )

            # Re-verify ownership and expiry timestamp under lock
            if (
                not reservation
                or reservation.status != "HELD"
                or seat.status != "HELD"
                or reservation.hold_expiration_timestamp != seat.held_expires_at
                or (
                    reservation.hold_expiration_timestamp is not None
                    and reservation.hold_expiration_timestamp > now
                )
            ):
                continue

            reservation.status = "EXPIRED"
            reservation.updated_at = now

            seat.status = "AVAILABLE"
            seat.held_expires_at = None
            seat.version += 1
            seat.updated_at = now

            session.add(
                OutboxEvent(
                    event_type="RESERVATION_EXPIRED",
                    aggregate_id=reservation.reservation_reference,
                    payload={
                        "reservationId": reservation.reservation_reference,
                        "tripId": str(reservation.trip_id),
                        "seatId": str(reservation.seat_id),
                        "expiredAt": now.isoformat(),
                    },
                    processing_status="PENDING",
                    created_at=now,
                )
            )
            expired += 1

        # Also process overdue route-based PNR bookings & segment seat allocations
        expired += _expire_booking_holds_in_session(session, now=now, limit=limit)

        session.commit()
        return expired
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _expire_booking_holds_in_session(session, *, now, limit: int = 50) -> int:
    overdue_bookings = (
        session.execute(
            select(Booking)
            .where(
                Booking.booking_status == "HELD",
                Booking.hold_expires_at.is_not(None),
                Booking.hold_expires_at <= now,
            )
            .order_by(Booking.hold_expires_at.asc(), Booking.booking_id.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )

    count = 0
    for booking in overdue_bookings:
        if booking.booking_status != "HELD" or (
            booking.hold_expires_at is not None and booking.hold_expires_at > now
        ):
            continue

        allocs = (
            session.execute(
                select(SeatAllocation)
                .where(
                    SeatAllocation.booking_id == booking.booking_id,
                    SeatAllocation.status == "HELD",
                )
                .order_by(SeatAllocation.allocation_id.asc())
                .with_for_update()
            )
            .scalars()
            .all()
        )
        for alloc in allocs:
            alloc.status = "EXPIRED"
            alloc.updated_at = now

        booking.booking_status = "EXPIRED"
        booking.updated_at = now
        session.add(
            OutboxEvent(
                event_type="BOOKING_EXPIRED",
                aggregate_id=booking.pnr,
                payload={
                    "pnr": booking.pnr,
                    "bookingId": str(booking.booking_id),
                    "expiredAt": now.isoformat(),
                },
                processing_status="PENDING",
                created_at=now,
            )
        )
        count += 1
    return count


def run_loop(poll_interval_seconds: int = 5, batch_size: int = 50) -> None:
    """Continuously poll and expire abandoned holds in bounded batches."""
    log.info("Starting SeatLock expiry worker (interval=%ss, batch=%s)", poll_interval_seconds, batch_size)
    while True:
        try:
            count = expire_batch(limit=batch_size)
            if count:
                log.info("Expired %s abandoned hold(s)", count)
        except Exception:
            log.exception("Expiry worker batch failed; continuing after sleep")
        time.sleep(poll_interval_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="SeatLock Hold Expiry Worker")
    parser.add_argument("--once", action="store_true", help="Run a single batch and exit")
    parser.add_argument("--interval", type=int, default=5, help="Poll interval in seconds")
    parser.add_argument("--limit", type=int, default=50, help="Batch size")
    args = parser.parse_args()

    if args.once:
        expired_count = expire_batch(limit=args.limit)
        log.info("Single batch complete: expired %s hold(s)", expired_count)
    else:
        run_loop(poll_interval_seconds=args.interval, batch_size=args.limit)
