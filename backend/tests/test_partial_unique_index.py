import pytest
import uuid
from decimal import Decimal
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.user import User
from app.db.models.trip import Trip
from app.db.models.seat import Seat
from app.db.models.trip_seat import TripSeat
from app.db.models.reservation import Reservation


def test_partial_unique_index_lifecycle_enforcement(
    db: Session, sample_user: User, sample_trip: Trip, sample_seat: Seat, sample_trip_seat: TripSeat
):
    """
    CRITICAL DATABASE INVARIANT TEST:
    Enforces Invariant A: At most one active reservation per trip-seat combination.
    Uses PostgreSQL partial unique index:
    CREATE UNIQUE INDEX uq_active_trip_seat ON reservations (trip_id, seat_id)
    WHERE status IN ('HELD', 'CONFIRMED');

    Verification Steps:
    1. Insert active HELD reservation for (trip, seat) -> SUCCEEDS.
    2. Attempt second active HELD reservation for same (trip, seat) -> FAILS (PostgreSQL rejects).
    3. Attempt active CONFIRMED reservation for same (trip, seat) -> FAILS (PostgreSQL rejects).
    4. Transition first reservation to CANCELLED -> SUCCEEDS.
    5. Insert new active HELD reservation for same (trip, seat) -> SUCCEEDS.
    6. Transition new reservation to CONFIRMED -> SUCCEEDS.
    7. Attempt another active reservation while CONFIRMED -> FAILS (PostgreSQL rejects).
    8. Transition CONFIRMED to EXPIRED -> SUCCEEDS.
    9. Insert another active reservation -> SUCCEEDS.
    """

    # 1. Create User 2 for concurrent reservation attempts
    user2 = User(
        full_name="Second Passenger",
        email=f"passenger2-{uuid.uuid4().hex[:6]}@example.com",
    )
    db.add(user2)
    db.flush()

    # Step 1: Insert an active HELD reservation for (sample_trip, sample_seat)
    res1 = Reservation(
        reservation_reference="SL-TEST-ACTIVE-001",
        user_id=sample_user.id,
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="HELD",
        base_fare=Decimal("1100.00"),
        seat_surcharge=Decimal("50.00"),
        reservation_fee=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        total_amount=Decimal("1300.00"),
    )
    db.add(res1)
    db.flush()
    assert res1.id is not None
    assert res1.status == "HELD"

    # Step 2: Attempt to insert another active HELD reservation for the same trip and seat
    # Using savepoint (begin_nested) so PostgreSQL rollback only reverts the failed duplicate
    with pytest.raises(IntegrityError) as excinfo:
        with db.begin_nested():
            res2_held = Reservation(
                reservation_reference="SL-TEST-DUPLICATE-HELD",
                user_id=user2.id,
                trip_id=sample_trip.id,
                seat_id=sample_seat.id,
                status="HELD",
                base_fare=Decimal("1100.00"),
                seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"),
                service_charge=Decimal("100.00"),
                total_amount=Decimal("1300.00"),
            )
            db.add(res2_held)
            db.flush()
    assert "uq_active_trip_seat" in str(excinfo.value)

    # Step 3: Attempt to insert a CONFIRMED reservation while HELD exists -> must also fail
    with pytest.raises(IntegrityError) as excinfo:
        with db.begin_nested():
            res2_confirmed = Reservation(
                reservation_reference="SL-TEST-DUPLICATE-CONFIRMED",
                user_id=user2.id,
                trip_id=sample_trip.id,
                seat_id=sample_seat.id,
                status="CONFIRMED",
                base_fare=Decimal("1100.00"),
                seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"),
                service_charge=Decimal("100.00"),
                total_amount=Decimal("1300.00"),
            )
            db.add(res2_confirmed)
            db.flush()
    assert "uq_active_trip_seat" in str(excinfo.value)

    # Step 4: Transition res1 to CANCELLED
    res1.status = "CANCELLED"
    db.flush()
    assert res1.status == "CANCELLED"

    # Step 5: Now verify a new active reservation for that seat CAN be inserted!
    res3 = Reservation(
        reservation_reference="SL-TEST-ACTIVE-002",
        user_id=user2.id,
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="HELD",
        base_fare=Decimal("1100.00"),
        seat_surcharge=Decimal("50.00"),
        reservation_fee=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        total_amount=Decimal("1300.00"),
    )
    db.add(res3)
    db.flush()
    assert res3.id is not None
    assert res3.status == "HELD"

    # Step 6: Transition res3 to CONFIRMED
    res3.status = "CONFIRMED"
    db.flush()
    assert res3.status == "CONFIRMED"

    # Step 7: Verify that a CONFIRMED reservation continues to prevent another active reservation
    with pytest.raises(IntegrityError) as excinfo:
        with db.begin_nested():
            res4 = Reservation(
                reservation_reference="SL-TEST-BLOCKED-BY-CONFIRMED",
                user_id=sample_user.id,
                trip_id=sample_trip.id,
                seat_id=sample_seat.id,
                status="HELD",
                base_fare=Decimal("1100.00"),
                seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"),
                service_charge=Decimal("100.00"),
                total_amount=Decimal("1300.00"),
            )
            db.add(res4)
            db.flush()
    assert "uq_active_trip_seat" in str(excinfo.value)

    # Step 8: Transition res3 to EXPIRED
    res3.status = "EXPIRED"
    db.flush()
    assert res3.status == "EXPIRED"

    # Step 9: Verify another active reservation can now be inserted
    res5 = Reservation(
        reservation_reference="SL-TEST-ACTIVE-003",
        user_id=sample_user.id,
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="HELD",
        base_fare=Decimal("1100.00"),
        seat_surcharge=Decimal("50.00"),
        reservation_fee=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        total_amount=Decimal("1300.00"),
    )
    db.add(res5)
    db.flush()
    assert res5.id is not None
    assert res5.status == "HELD"


def test_inactive_historical_reservations_allow_multiple_entries(
    db: Session, sample_user: User, sample_trip: Trip, sample_seat: Seat, sample_trip_seat: TripSeat
):
    """
    Verify that inactive statuses ('EXPIRED', 'CANCELLED') do NOT conflict with each other
    for the same trip and seat, allowing historical audit retention.
    """
    # Cancelled reservation
    res_cancelled = Reservation(
        reservation_reference="SL-AUDIT-CANCELLED",
        user_id=sample_user.id,
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="CANCELLED",
        base_fare=Decimal("1100.00"),
        seat_surcharge=Decimal("50.00"),
        reservation_fee=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        total_amount=Decimal("1300.00"),
    )
    db.add(res_cancelled)
    db.flush()

    # Expired reservation for same seat
    res_expired = Reservation(
        reservation_reference="SL-AUDIT-EXPIRED",
        user_id=sample_user.id,
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="EXPIRED",
        base_fare=Decimal("1100.00"),
        seat_surcharge=Decimal("50.00"),
        reservation_fee=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        total_amount=Decimal("1300.00"),
    )
    db.add(res_expired)
    db.flush()

    # Both coexist cleanly in history without partial unique index violation
    assert res_cancelled.id is not None
    assert res_expired.id is not None
