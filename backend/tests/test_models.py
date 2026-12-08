import pytest
import uuid
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.user import User
from app.db.models.trip import Trip
from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip_seat import TripSeat
from app.db.models.reservation import Reservation
from app.db.models.outbox import OutboxEvent


def test_database_connection(db: Session):
    """Verify live PostgreSQL connectivity and version retrieval."""
    result = db.execute(text("SELECT version();")).scalar()
    assert result is not None
    assert "PostgreSQL" in result


def test_user_creation_and_email_uniqueness(db: Session):
    """Verify User model creation and rejection of duplicate email."""
    email = f"duplicate-{uuid.uuid4().hex[:6]}@example.com"
    user1 = User(full_name="User One", email=email)
    db.add(user1)
    db.flush()

    assert user1.id is not None
    assert user1.email == email

    user2 = User(full_name="User Two", email=email)
    db.add(user2)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_foreign_key_integrity_coach(db: Session):
    """Verify inserting a Coach referencing a non-existent Trip raises FK violation."""
    orphan_coach = Coach(
        trip_id=uuid.uuid4(),  # Random non-existent trip
        coach_code="B1",
        travel_class="2A",
        capacity=48,
        rows=8,
        columns_per_row=6,
        layout_pattern="2-aisle-2-side-2",
    )
    db.add(orphan_coach)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_foreign_key_integrity_seat(db: Session):
    """Verify inserting a Seat referencing a non-existent Coach raises FK violation."""
    orphan_seat = Seat(
        coach_id=uuid.uuid4(),
        seat_number="1A",
        row_number=1,
        column_code="A",
        berth_classification="WINDOW",
    )
    db.add(orphan_seat)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_unique_coach_code_per_trip(db: Session, sample_trip: Trip):
    """Verify unique constraint on (trip_id, coach_code)."""
    c1 = Coach(
        trip_id=sample_trip.id,
        coach_code="B1",
        travel_class="2A",
        capacity=48,
        rows=8,
        columns_per_row=6,
        layout_pattern="2-aisle-2-side-2",
    )
    db.add(c1)
    db.flush()

    c2 = Coach(
        trip_id=sample_trip.id,
        coach_code="B1",  # Duplicate coach_code for same trip
        travel_class="2A",
        capacity=48,
        rows=8,
        columns_per_row=6,
        layout_pattern="2-aisle-2-side-2",
    )
    db.add(c2)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_unique_seat_number_per_coach(db: Session, sample_coach: Coach):
    """Verify unique constraint on (coach_id, seat_number)."""
    s1 = Seat(
        coach_id=sample_coach.id,
        seat_number="1A",
        row_number=1,
        column_code="A",
        berth_classification="WINDOW",
    )
    db.add(s1)
    db.flush()

    s2 = Seat(
        coach_id=sample_coach.id,
        seat_number="1A",  # Duplicate seat_number in same coach
        row_number=1,
        column_code="A",
        berth_classification="WINDOW",
    )
    db.add(s2)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_check_constraint_berth_classification(db: Session, sample_coach: Coach):
    """Verify invalid berth classification is rejected by database check constraint."""
    invalid_seat = Seat(
        coach_id=sample_coach.id,
        seat_number="1X",
        row_number=1,
        column_code="X",
        berth_classification="INVALID_BERTH",
    )
    db.add(invalid_seat)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_check_constraint_inventory_status(db: Session, sample_trip: Trip, sample_seat: Seat):
    """Verify invalid inventory status is rejected by check constraint."""
    invalid_inv = TripSeat(
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="INVALID_STATUS",
        fare_surcharge=Decimal("0.00"),
    )
    db.add(invalid_inv)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_check_constraint_reservation_status(db: Session, sample_user: User, sample_trip: Trip, sample_seat: Seat):
    """Verify invalid reservation status is rejected by check constraint."""
    invalid_res = Reservation(
        reservation_reference="SL-TEST-INVALID",
        user_id=sample_user.id,
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="PENDING_APPROVAL",  # Must be HELD, CONFIRMED, EXPIRED, or CANCELLED
        base_fare=Decimal("1100.00"),
        seat_surcharge=Decimal("50.00"),
        reservation_fee=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        total_amount=Decimal("1300.00"),
    )
    db.add(invalid_res)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_unique_trip_seat_inventory(db: Session, sample_trip: Trip, sample_seat: Seat):
    """Verify unique constraint on (trip_id, seat_id) in trip_seats inventory table."""
    ts1 = TripSeat(
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="AVAILABLE",
    )
    db.add(ts1)
    db.flush()

    ts2 = TripSeat(
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,  # Duplicate inventory record for same trip-seat
        status="AVAILABLE",
    )
    db.add(ts2)
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.flush()


def test_outbox_event_creation(db: Session):
    """Verify OutboxEvent model persistence and JSONB payload integrity."""
    event = OutboxEvent(
        event_type="RESERVATION_HELD",
        aggregate_id=str(uuid.uuid4()),
        payload={"tripId": "12951", "seatNumber": "1E", "holdDurationSeconds": 600},
        processing_status="PENDING",
    )
    db.add(event)
    db.flush()

    assert event.id is not None
    assert event.payload["seatNumber"] == "1E"
    assert event.retry_count == 0


def test_composite_foreign_key_reservation_trip_seat(
    db: Session, sample_user: User, sample_trip: Trip, sample_seat: Seat
):
    """
    Verify that creating a Reservation for a (trip_id, seat_id) pair that does NOT
    exist in the trip_seats inventory table is rejected by PostgreSQL.
    """
    orphan_reservation = Reservation(
        reservation_reference="SL-ORPHAN-TEST",
        user_id=sample_user.id,
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,  # (sample_trip, sample_seat) not inserted into trip_seats
        status="HELD",
        base_fare=Decimal("1100.00"),
        seat_surcharge=Decimal("50.00"),
        reservation_fee=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        total_amount=Decimal("1300.00"),
    )
    db.add(orphan_reservation)
    with pytest.raises(IntegrityError) as excinfo:
        with db.begin_nested():
            db.flush()
    assert "fk_reservations_trip_seat_inventory" in str(excinfo.value)

