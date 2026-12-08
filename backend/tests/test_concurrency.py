import concurrent.futures
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal
import threading
import uuid
import pytest
from sqlalchemy import select, text
from fastapi import HTTPException

from app.db.models.trip import Trip
from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip_seat import TripSeat
from app.db.models.reservation import Reservation
from app.db.models.user import User
from app.db.models.outbox import OutboxEvent
from app.db.models.idempotency import IdempotencyRecord
from app.schemas.reservations import ReservationHoldRequest, PassengerSchema
from app.services.reservation_service import (
    cancel_reservation,
    confirm_reservation,
    create_reservation_hold,
)
from app.workers.expiry_worker import expire_batch
from tests.conftest import TestingSessionLocal


def test_50_concurrent_holds_single_winner():
    """
    CRITICAL HIGH-CONCURRENCY STRESS TEST (Part 10.E):
    50 simultaneous client booking requests targeting the exact same physical seat.
    Each client runs in an independent thread with its own PostgreSQL connection/session
    and a unique Idempotency-Key.

    Expected Invariant Guarantee:
    - Successful holds: Exactly 1 (HTTP 201).
    - Conflict rejections: Exactly 49 (HTTP 409).
    - Active HELD reservations in PostgreSQL: Exactly 1.
    - Physical seat inventory status: 'HELD'.
    - Unexpected database exceptions: 0.
    """
    # 1. Setup committed test trip and seat so all 50 PostgreSQL connections can query them
    setup_session = TestingSessionLocal()
    trip_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    seat_id = uuid.uuid4()
    trip_seat_id = uuid.uuid4()

    trip = Trip(
        id=trip_id,
        train_number=f"T-STRESS-{trip_id.hex[:4]}",
        train_name="Stress Express",
        origin_station_code="NDLS",
        destination_station_code="MMCT",
        departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
        arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
        travel_date=date(2026, 11, 10),
        base_fare=Decimal("1100.00"),
        currency="INR",
    )
    coach = Coach(
        id=coach_id,
        trip_id=trip_id,
        coach_code="B2",
        travel_class="2A",
        capacity=48,
        rows=8,
        columns_per_row=6,
        layout_pattern="2-aisle-2-side-2",
    )
    seat = Seat(
        id=seat_id,
        coach_id=coach_id,
        seat_number="1E",
        row_number=1,
        column_code="E",
        berth_classification="SIDE_LOWER",
    )
    trip_seat = TripSeat(
        id=trip_seat_id,
        trip_id=trip_id,
        seat_id=seat_id,
        status="AVAILABLE",
        fare_surcharge=Decimal("50.00"),
    )
    setup_session.add_all([trip, coach, seat, trip_seat])
    setup_session.commit()
    setup_session.close()

    num_clients = 50
    trip_id_str = str(trip_id)
    seat_id_str = str(seat_id)

    def client_booking_worker(worker_idx: int):
        session = TestingSessionLocal()
        idemp_key = f"concurrent-stress-key-{worker_idx}-{uuid.uuid4()}"
        request_data = ReservationHoldRequest(
            tripId=trip_id_str,
            seatId=seat_id_str,
            seatNumber="1E",
            coachCode="B2",
            passenger=PassengerSchema(
                fullName=f"Concurrent Passenger {worker_idx}",
                email=f"passenger-{worker_idx}@concurrency-test.com",
            ),
        )
        try:
            res = create_reservation_hold(session, request_data, idempotency_key=idemp_key)
            return ("SUCCESS", worker_idx, res)
        except HTTPException as exc:
            return ("HTTP_ERROR", worker_idx, exc.status_code, exc.detail)
        except Exception as exc:
            return ("UNEXPECTED_EXCEPTION", worker_idx, str(exc))
        finally:
            session.close()

    print(f"\n🚀 Launching {num_clients} concurrent threads competing for Seat 1E...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=num_clients) as executor:
        futures = [executor.submit(client_booking_worker, i) for i in range(num_clients)]
        results = [f.result() for f in concurrent.futures.as_completed(futures)]

    successes = [r for r in results if r[0] == "SUCCESS"]
    conflicts = [r for r in results if r[0] == "HTTP_ERROR" and r[2] == 409]
    unexpected = [r for r in results if r[0] == "UNEXPECTED_EXCEPTION" or (r[0] == "HTTP_ERROR" and r[2] != 409)]

    print(f"\n📊 Concurrency Results Summary:")
    print(f"  - Total Clients Dispatched: {num_clients}")
    print(f"  - Successful Holds (HTTP 201): {len(successes)}")
    print(f"  - Conflict Rejections (HTTP 409): {len(conflicts)}")
    print(f"  - Unexpected Failures: {len(unexpected)}")

    assert len(unexpected) == 0, f"Encountered unexpected exceptions: {unexpected}"
    assert len(successes) == 1, f"Expected exactly 1 winner, but got {len(successes)}"
    assert len(conflicts) == 49, f"Expected exactly 49 conflicts, but got {len(conflicts)}"

    # Verify authoritative database state using fresh session
    verify_session = TestingSessionLocal()
    try:
        winner = successes[0][2]
        winner_ref = winner["reservationId"]

        # 1. Exactly one active HELD reservation in PostgreSQL
        stmt_res_count = (
            select(text("count(*)"))
            .select_from(Reservation)
            .where(
                Reservation.trip_id == trip_id,
                Reservation.seat_id == seat_id,
                Reservation.status == "HELD",
            )
        )
        active_count = verify_session.execute(stmt_res_count).scalar()
        assert active_count == 1, f"Expected 1 active reservation in PostgreSQL, got {active_count}"

        # 2. Check inventory state in trip_seats
        stmt_ts = (
            select(TripSeat)
            .where(
                TripSeat.trip_id == trip_id,
                TripSeat.seat_id == seat_id,
            )
        )
        ts_record = verify_session.execute(stmt_ts).scalar_one()
        assert ts_record.status == "HELD"
        assert ts_record.held_expires_at is not None

        # Clean up
        verify_session.execute(text("DELETE FROM idempotency_records WHERE reservation_id IN (SELECT id FROM reservations WHERE trip_id = :t)"), {"t": trip_id})
        verify_session.execute(text("DELETE FROM reservations WHERE trip_id = :t"), {"t": trip_id})
        verify_session.execute(text("DELETE FROM trip_seats WHERE trip_id = :t"), {"t": trip_id})
        verify_session.execute(text("DELETE FROM seats WHERE coach_id = :c"), {"c": coach_id})
        verify_session.execute(text("DELETE FROM coaches WHERE trip_id = :t"), {"t": trip_id})
        verify_session.execute(text("DELETE FROM trips WHERE id = :t"), {"t": trip_id})
        verify_session.commit()
    finally:
        verify_session.close()


def test_synchronized_expiry_worker_vs_confirm_race():
    """
    Synchronized race between expire_batch and confirm_reservation on an expired hold.
    Only one legal transition wins; the expired hold cannot be resurrected or cause
    inventory mismatch.
    """
    setup = TestingSessionLocal()
    trip_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    seat_id = uuid.uuid4()
    user_id = uuid.uuid4()
    res_ref = f"SL-RACE-EXP-{uuid.uuid4().hex[:6]}"
    past = datetime.now(timezone.utc) - timedelta(seconds=5)

    try:
        setup.add(User(id=user_id, full_name="Race User", email=f"race-{uuid.uuid4().hex[:6]}@example.com"))
        setup.add(
            Trip(
                id=trip_id, train_number=f"RC-{trip_id.hex[:4]}", train_name="Race Express",
                origin_station_code="NDLS", destination_station_code="MMCT",
                departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
                arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
                travel_date=date(2026, 11, 10), base_fare=Decimal("1100.00"), currency="INR",
            )
        )
        setup.add(Coach(id=coach_id, trip_id=trip_id, coach_code="B2", travel_class="2A", capacity=48, rows=8, columns_per_row=6, layout_pattern="2-aisle-2-side-2"))
        setup.add(Seat(id=seat_id, coach_id=coach_id, seat_number="1E", row_number=1, column_code="E", berth_classification="SIDE_LOWER"))
        setup.flush()
        setup.add(TripSeat(trip_id=trip_id, seat_id=seat_id, status="HELD", held_expires_at=past, fare_surcharge=Decimal("50.00")))
        setup.flush()
        setup.add(
            Reservation(
                reservation_reference=res_ref, user_id=user_id, trip_id=trip_id, seat_id=seat_id,
                status="HELD", hold_expiration_timestamp=past,
                base_fare=Decimal("1100.00"), seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"), service_charge=Decimal("100.00"), total_amount=Decimal("1300.00"),
            )
        )
        setup.commit()
    finally:
        setup.close()

    barrier = threading.Barrier(2)

    def run_confirm():
        barrier.wait(timeout=5)
        s = TestingSessionLocal()
        try:
            confirm_reservation(s, res_ref)
            return ("CONFIRMED", 200)
        except HTTPException as exc:
            return ("HTTP", exc.status_code)
        finally:
            s.close()

    def run_worker():
        barrier.wait(timeout=5)
        return ("EXPIRED", expire_batch(session_factory=TestingSessionLocal, limit=50))

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f_confirm = pool.submit(run_confirm)
            f_worker = pool.submit(run_worker)
            confirm_out = f_confirm.result()
            worker_out = f_worker.result()

        # Since hold is already expired, confirm must NEVER return 200 (expects 410 or 409)
        assert confirm_out[0] == "HTTP" and confirm_out[1] in (409, 410)

        verify = TestingSessionLocal()
        try:
            r = verify.execute(select(Reservation).where(Reservation.reservation_reference == res_ref)).scalar_one()
            ts = verify.execute(select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_id)).scalar_one()
            assert r.status == "EXPIRED"
            assert ts.status == "AVAILABLE"
        finally:
            verify.close()
    finally:
        cleanup = TestingSessionLocal()
        try:
            cleanup.execute(text("DELETE FROM payment_attempts WHERE reservation_id IN (SELECT id FROM reservations WHERE trip_id = :t)"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM outbox_events WHERE aggregate_id = :ref"), {"ref": res_ref})
            cleanup.execute(text("DELETE FROM reservations WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trip_seats WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM seats WHERE coach_id = :c"), {"c": coach_id})
            cleanup.execute(text("DELETE FROM coaches WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trips WHERE id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            cleanup.commit()
        finally:
            cleanup.close()


def test_synchronized_confirm_vs_cancel_race():
    """
    Synchronized race between confirm_reservation and cancel_reservation on an active hold.
    Exactly one operation succeeds, the losing operation rejects cleanly, and DB stays consistent.
    """
    setup = TestingSessionLocal()
    trip_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    seat_id = uuid.uuid4()
    user_id = uuid.uuid4()
    res_ref = f"SL-RACE-CC-{uuid.uuid4().hex[:6]}"
    future = datetime.now(timezone.utc) + timedelta(minutes=10)

    try:
        setup.add(User(id=user_id, full_name="CC Race User", email=f"cc-{uuid.uuid4().hex[:6]}@example.com"))
        setup.add(
            Trip(
                id=trip_id, train_number=f"CC-{trip_id.hex[:4]}", train_name="CC Express",
                origin_station_code="NDLS", destination_station_code="MMCT",
                departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
                arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
                travel_date=date(2026, 11, 10), base_fare=Decimal("1100.00"), currency="INR",
            )
        )
        setup.add(Coach(id=coach_id, trip_id=trip_id, coach_code="B2", travel_class="2A", capacity=48, rows=8, columns_per_row=6, layout_pattern="2-aisle-2-side-2"))
        setup.add(Seat(id=seat_id, coach_id=coach_id, seat_number="1E", row_number=1, column_code="E", berth_classification="SIDE_LOWER"))
        setup.flush()
        setup.add(TripSeat(trip_id=trip_id, seat_id=seat_id, status="HELD", held_expires_at=future, fare_surcharge=Decimal("50.00")))
        setup.flush()
        setup.add(
            Reservation(
                reservation_reference=res_ref, user_id=user_id, trip_id=trip_id, seat_id=seat_id,
                status="HELD", hold_expiration_timestamp=future,
                base_fare=Decimal("1100.00"), seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"), service_charge=Decimal("100.00"), total_amount=Decimal("1300.00"),
            )
        )
        setup.commit()
    finally:
        setup.close()

    barrier = threading.Barrier(2)

    def run_confirm():
        barrier.wait(timeout=5)
        s = TestingSessionLocal()
        try:
            confirm_reservation(s, res_ref)
            return ("OK", 200)
        except HTTPException as exc:
            return ("HTTP", exc.status_code)
        finally:
            s.close()

    def run_cancel():
        barrier.wait(timeout=5)
        s = TestingSessionLocal()
        try:
            cancel_reservation(s, res_ref)
            return ("OK", 200)
        except HTTPException as exc:
            return ("HTTP", exc.status_code)
        finally:
            s.close()

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(run_confirm)
            f2 = pool.submit(run_cancel)
            out1 = f1.result()
            out2 = f2.result()

        # Exactly one winner (OK) and one clean HTTP rejection (400 or 409)
        ok_count = sum(1 for o in (out1, out2) if o[0] == "OK")
        assert ok_count == 1, f"Expected 1 winner, got confirm={out1}, cancel={out2}"

        verify = TestingSessionLocal()
        try:
            r = verify.execute(select(Reservation).where(Reservation.reservation_reference == res_ref)).scalar_one()
            ts = verify.execute(select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_id)).scalar_one()
            if r.status == "CONFIRMED":
                assert ts.status == "BOOKED"
            else:
                assert r.status == "CANCELLED"
                assert ts.status == "AVAILABLE"
        finally:
            verify.close()
    finally:
        cleanup = TestingSessionLocal()
        try:
            cleanup.execute(text("DELETE FROM payment_attempts WHERE reservation_id IN (SELECT id FROM reservations WHERE trip_id = :t)"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM outbox_events WHERE aggregate_id = :ref"), {"ref": res_ref})
            cleanup.execute(text("DELETE FROM reservations WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trip_seats WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM seats WHERE coach_id = :c"), {"c": coach_id})
            cleanup.execute(text("DELETE FROM coaches WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trips WHERE id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            cleanup.commit()
        finally:
            cleanup.close()


def test_concurrent_same_idempotency_key():
    """
    Test 10 concurrent threads submitting with the EXACT SAME Idempotency-Key.
    Must never create duplicate reservations.
    All successful responses must return the same reservation reference.
    """
    setup_session = TestingSessionLocal()
    trip_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    seat_id = uuid.uuid4()

    trip = Trip(
        id=trip_id,
        train_number=f"T-IDEMP-{trip_id.hex[:4]}",
        train_name="Idempotency Express",
        origin_station_code="NDLS",
        destination_station_code="MMCT",
        departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
        arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
        travel_date=date(2026, 11, 10),
        base_fare=Decimal("1100.00"),
        currency="INR",
    )
    coach = Coach(
        id=coach_id,
        trip_id=trip_id,
        coach_code="B2",
        travel_class="2A",
        capacity=48,
        rows=8,
        columns_per_row=6,
        layout_pattern="2-aisle-2-side-2",
    )
    seat = Seat(
        id=seat_id,
        coach_id=coach_id,
        seat_number="1E",
        row_number=1,
        column_code="E",
        berth_classification="SIDE_LOWER",
    )
    trip_seat = TripSeat(
        trip_id=trip_id,
        seat_id=seat_id,
        status="AVAILABLE",
        fare_surcharge=Decimal("50.00"),
    )
    setup_session.add_all([trip, coach, seat, trip_seat])
    setup_session.commit()
    setup_session.close()

    trip_id_str = str(trip_id)
    seat_id_str = str(seat_id)
    shared_key = f"shared-idemp-key-{uuid.uuid4()}"
    num_threads = 10

    def worker_same_key(idx: int):
        session = TestingSessionLocal()
        data = ReservationHoldRequest(
            tripId=trip_id_str,
            seatId=seat_id_str,
            seatNumber="1E",
            coachCode="B2",
            passenger=PassengerSchema(
                fullName="Idempotent Passenger",
                email="idemp.passenger@example.com",
            ),
        )
        try:
            res = create_reservation_hold(session, data, idempotency_key=shared_key)
            return ("SUCCESS", idx, res["reservationId"])
        except HTTPException as exc:
            return ("HTTP_ERROR", idx, exc.status_code)
        finally:
            session.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as executor:
        futures = [executor.submit(worker_same_key, i) for i in range(num_threads)]
        results = [f.result() for f in concurrent.futures.as_completed(futures)]

    successes = [r for r in results if r[0] == "SUCCESS"]
    assert len(successes) >= 1, "Expected at least 1 successful hold response"

    # Verify that all successful results refer to the exact same reservation
    first_ref = successes[0][2]
    for s in successes:
        assert s[2] == first_ref

    # Verify only 1 reservation was created in PostgreSQL
    verify_session = TestingSessionLocal()
    try:
        stmt = (
            select(text("count(*)"))
            .select_from(Reservation)
            .where(Reservation.reservation_reference == first_ref)
        )
        count = verify_session.execute(stmt).scalar()
        assert count == 1, f"Expected exactly 1 reservation in DB, got {count}"

        # Clean up
        verify_session.execute(text("DELETE FROM idempotency_records WHERE reservation_id IN (SELECT id FROM reservations WHERE trip_id = :t)"), {"t": trip_id})
        verify_session.execute(text("DELETE FROM reservations WHERE trip_id = :t"), {"t": trip_id})
        verify_session.execute(text("DELETE FROM trip_seats WHERE trip_id = :t"), {"t": trip_id})
        verify_session.execute(text("DELETE FROM seats WHERE coach_id = :c"), {"c": coach_id})
        verify_session.execute(text("DELETE FROM coaches WHERE trip_id = :t"), {"t": trip_id})
        verify_session.execute(text("DELETE FROM trips WHERE id = :t"), {"t": trip_id})
        verify_session.commit()
    finally:
        verify_session.close()


def test_synchronized_expiry_worker_vs_confirm_race():
    """
    Synchronized race between expire_batch and confirm_reservation on an expired hold.
    Only one legal transition wins; the expired hold cannot be resurrected or cause
    inventory mismatch.
    """
    setup = TestingSessionLocal()
    trip_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    seat_id = uuid.uuid4()
    user_id = uuid.uuid4()
    res_ref = f"SL-RACE-EXP-{uuid.uuid4().hex[:6]}"
    past = datetime.now(timezone.utc) - timedelta(seconds=5)

    try:
        setup.add(User(id=user_id, full_name="Race User", email=f"race-{uuid.uuid4().hex[:6]}@example.com"))
        setup.add(
            Trip(
                id=trip_id, train_number=f"RC-{trip_id.hex[:4]}", train_name="Race Express",
                origin_station_code="NDLS", destination_station_code="MMCT",
                departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
                arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
                travel_date=date(2026, 11, 10), base_fare=Decimal("1100.00"), currency="INR",
            )
        )
        setup.add(Coach(id=coach_id, trip_id=trip_id, coach_code="B2", travel_class="2A", capacity=48, rows=8, columns_per_row=6, layout_pattern="2-aisle-2-side-2"))
        setup.add(Seat(id=seat_id, coach_id=coach_id, seat_number="1E", row_number=1, column_code="E", berth_classification="SIDE_LOWER"))
        setup.flush()
        setup.add(TripSeat(trip_id=trip_id, seat_id=seat_id, status="HELD", held_expires_at=past, fare_surcharge=Decimal("50.00")))
        setup.flush()
        setup.add(
            Reservation(
                reservation_reference=res_ref, user_id=user_id, trip_id=trip_id, seat_id=seat_id,
                status="HELD", hold_expiration_timestamp=past,
                base_fare=Decimal("1100.00"), seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"), service_charge=Decimal("100.00"), total_amount=Decimal("1300.00"),
            )
        )
        setup.commit()
    finally:
        setup.close()

    barrier = threading.Barrier(2)

    def run_confirm():
        barrier.wait(timeout=5)
        s = TestingSessionLocal()
        try:
            confirm_reservation(s, res_ref)
            return ("CONFIRMED", 200)
        except HTTPException as exc:
            return ("HTTP", exc.status_code)
        finally:
            s.close()

    def run_worker():
        barrier.wait(timeout=5)
        return ("EXPIRED", expire_batch(session_factory=TestingSessionLocal, limit=50))

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f_confirm = pool.submit(run_confirm)
            f_worker = pool.submit(run_worker)
            confirm_out = f_confirm.result()
            worker_out = f_worker.result()

        # Since hold is already expired, confirm must NEVER return 200 (expects 410 or 409)
        assert confirm_out[0] == "HTTP" and confirm_out[1] in (409, 410)

        verify = TestingSessionLocal()
        try:
            r = verify.execute(select(Reservation).where(Reservation.reservation_reference == res_ref)).scalar_one()
            ts = verify.execute(select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_id)).scalar_one()
            assert r.status == "EXPIRED"
            assert ts.status == "AVAILABLE"
        finally:
            verify.close()
    finally:
        cleanup = TestingSessionLocal()
        try:
            cleanup.execute(text("DELETE FROM payment_attempts WHERE reservation_id IN (SELECT id FROM reservations WHERE trip_id = :t)"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM outbox_events WHERE aggregate_id = :ref"), {"ref": res_ref})
            cleanup.execute(text("DELETE FROM reservations WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trip_seats WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM seats WHERE coach_id = :c"), {"c": coach_id})
            cleanup.execute(text("DELETE FROM coaches WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trips WHERE id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            cleanup.commit()
        finally:
            cleanup.close()


def test_synchronized_confirm_vs_cancel_race():
    """
    Synchronized race between confirm_reservation and cancel_reservation on an active hold.
    Exactly one operation succeeds, the losing operation rejects cleanly, and DB stays consistent.
    """
    setup = TestingSessionLocal()
    trip_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    seat_id = uuid.uuid4()
    user_id = uuid.uuid4()
    res_ref = f"SL-RACE-CC-{uuid.uuid4().hex[:6]}"
    future = datetime.now(timezone.utc) + timedelta(minutes=10)

    try:
        setup.add(User(id=user_id, full_name="CC Race User", email=f"cc-{uuid.uuid4().hex[:6]}@example.com"))
        setup.add(
            Trip(
                id=trip_id, train_number=f"CC-{trip_id.hex[:4]}", train_name="CC Express",
                origin_station_code="NDLS", destination_station_code="MMCT",
                departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
                arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
                travel_date=date(2026, 11, 10), base_fare=Decimal("1100.00"), currency="INR",
            )
        )
        setup.add(Coach(id=coach_id, trip_id=trip_id, coach_code="B2", travel_class="2A", capacity=48, rows=8, columns_per_row=6, layout_pattern="2-aisle-2-side-2"))
        setup.add(Seat(id=seat_id, coach_id=coach_id, seat_number="1E", row_number=1, column_code="E", berth_classification="SIDE_LOWER"))
        setup.flush()
        setup.add(TripSeat(trip_id=trip_id, seat_id=seat_id, status="HELD", held_expires_at=future, fare_surcharge=Decimal("50.00")))
        setup.flush()
        setup.add(
            Reservation(
                reservation_reference=res_ref, user_id=user_id, trip_id=trip_id, seat_id=seat_id,
                status="HELD", hold_expiration_timestamp=future,
                base_fare=Decimal("1100.00"), seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"), service_charge=Decimal("100.00"), total_amount=Decimal("1300.00"),
            )
        )
        setup.commit()
    finally:
        setup.close()

    barrier = threading.Barrier(2)

    def run_confirm():
        barrier.wait(timeout=5)
        s = TestingSessionLocal()
        try:
            confirm_reservation(s, res_ref)
            return ("OK", 200)
        except HTTPException as exc:
            return ("HTTP", exc.status_code)
        finally:
            s.close()

    def run_cancel():
        barrier.wait(timeout=5)
        s = TestingSessionLocal()
        try:
            cancel_reservation(s, res_ref)
            return ("OK", 200)
        except HTTPException as exc:
            return ("HTTP", exc.status_code)
        finally:
            s.close()

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(run_confirm)
            f2 = pool.submit(run_cancel)
            out1 = f1.result()
            out2 = f2.result()

        # Exactly one winner (OK) and one clean HTTP rejection (400 or 409)
        ok_count = sum(1 for o in (out1, out2) if o[0] == "OK")
        assert ok_count == 1, f"Expected 1 winner, got confirm={out1}, cancel={out2}"

        verify = TestingSessionLocal()
        try:
            r = verify.execute(select(Reservation).where(Reservation.reservation_reference == res_ref)).scalar_one()
            ts = verify.execute(select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_id)).scalar_one()
            if r.status == "CONFIRMED":
                assert ts.status == "BOOKED"
            else:
                assert r.status == "CANCELLED"
                assert ts.status == "AVAILABLE"
        finally:
            verify.close()
    finally:
        cleanup = TestingSessionLocal()
        try:
            cleanup.execute(text("DELETE FROM payment_attempts WHERE reservation_id IN (SELECT id FROM reservations WHERE trip_id = :t)"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM outbox_events WHERE aggregate_id = :ref"), {"ref": res_ref})
            cleanup.execute(text("DELETE FROM reservations WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trip_seats WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM seats WHERE coach_id = :c"), {"c": coach_id})
            cleanup.execute(text("DELETE FROM coaches WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trips WHERE id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            cleanup.commit()
        finally:
            cleanup.close()
