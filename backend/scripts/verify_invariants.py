"""
Run SQL database invariant checks against PostgreSQL (PRD Appendix B).
Exits non-zero if any duplicate active reservation or inventory mismatch is detected.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db.session import SessionLocal


def check_invariants(session: Session) -> dict[str, int]:
    """Verify core SeatLock database invariants and return violation counts."""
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

    overlapping_segment_allocations = session.execute(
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

    booking_allocation_mismatch = session.execute(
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

    return {
        "duplicate_active_reservations": int(dup_active),
        "active_reservation_with_available_inventory": int(active_vs_available),
        "held_inventory_mismatch": int(held_mismatch),
        "confirmed_inventory_mismatch": int(confirmed_mismatch),
        "orphan_held_or_booked_inventory": int(orphan_inventory),
        "overdue_holds_pending_expiry": int(overdue_holds),
        "overlapping_segment_allocations": int(overlapping_segment_allocations),
        "booking_allocation_mismatch": int(booking_allocation_mismatch),
        "overdue_booking_holds_pending_expiry": int(overdue_booking_holds),
    }


def main() -> int:
    with SessionLocal() as session:
        report = check_invariants(session)
        for key, val in report.items():
            print(f"{key}: {val}")
        violations = (
            report["duplicate_active_reservations"]
            + report["active_reservation_with_available_inventory"]
            + report["held_inventory_mismatch"]
            + report["confirmed_inventory_mismatch"]
            + report["orphan_held_or_booked_inventory"]
            + report["overlapping_segment_allocations"]
            + report["booking_allocation_mismatch"]
        )
        return 1 if violations > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
