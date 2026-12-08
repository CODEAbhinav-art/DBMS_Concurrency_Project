from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.coach import Coach
from app.db.models.outbox import OutboxEvent
from app.db.models.payment_attempt import PaymentAttempt
from app.db.models.reservation import Reservation
from app.db.models.seat import Seat
from app.db.models.trip import Trip
from app.db.models.trip_seat import TripSeat
from app.db.models.user import User
from app.workers.expiry_worker import expire_batch
from app.workers.outbox_worker import process_outbox_batch
from tests.conftest import TestingSessionLocal


def test_payment_failure_records_attempt_and_allows_retry(
    client: TestClient,
    sample_trip: Trip,
    sample_coach: Coach,
    sample_seat: Seat,
    sample_trip_seat: TripSeat,
    db: Session,
    auth_headers,
):
    hold_res = client.post(
        "/api/v1/reservations",
        headers=auth_headers,
        json={
            "tripId": str(sample_trip.id),
            "seatId": str(sample_seat.id),
        },
    )
    assert hold_res.status_code == 201
    ref = hold_res.json()["reservationId"]

    # 1. Failed payment attempt
    fail_res = client.post(
        f"/api/v1/reservations/{ref}/confirm",
        headers=auth_headers,
        json={"paymentMethod": "SIMULATED_CARD", "paymentOutcome": "FAILURE"},
    )
    assert fail_res.status_code == 402
    assert fail_res.json()["detail"]["code"] == "PAYMENT_FAILED"

    # Reservation stays HELD and FAILED attempt is durably recorded
    detail_after_fail = client.get(f"/api/v1/reservations/{ref}", headers=auth_headers).json()
    assert detail_after_fail["status"] == "HELD"
    assert len(detail_after_fail["paymentAttempts"]) == 1
    assert detail_after_fail["paymentAttempts"][0]["status"] == "FAILED"

    # 2. Retry with payment success succeeds while hold is still valid
    ok_res = client.post(
        f"/api/v1/reservations/{ref}/confirm",
        headers=auth_headers,
        json={"paymentMethod": "SIMULATED_UPI", "paymentOutcome": "SUCCESS"},
    )
    assert ok_res.status_code == 200
    ok_data = ok_res.json()
    assert ok_data["status"] == "CONFIRMED"
    statuses = [pa["status"] for pa in ok_data["paymentAttempts"]]
    assert "SUCCEEDED" in statuses and "FAILED" in statuses


def test_late_payment_success_after_expiry_never_resurrects_hold(
    client: TestClient,
    sample_trip: Trip,
    sample_seat: Seat,
    sample_trip_seat: TripSeat,
    sample_user: User,
    db: Session,
    auth_headers,
):
    past_time = datetime.now(timezone.utc) - timedelta(minutes=2)
    expired_res = Reservation(
        reservation_reference=f"SL-LATE-{uuid.uuid4().hex[:8]}",
        user_id=sample_user.id,
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="HELD",
        hold_expiration_timestamp=past_time,
        base_fare=Decimal("1100.00"),
        seat_surcharge=Decimal("50.00"),
        reservation_fee=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        total_amount=Decimal("1300.00"),
    )
    db.add(expired_res)
    sample_trip_seat.status = "HELD"
    sample_trip_seat.held_expires_at = past_time
    db.flush()

    res = client.post(
        f"/api/v1/reservations/{expired_res.reservation_reference}/confirm",
        headers=auth_headers,
        json={"paymentMethod": "SIMULATED_CARD", "paymentOutcome": "SUCCESS"},
    )
    assert res.status_code == 410
    assert res.json()["detail"]["code"] == "HOLD_EXPIRED"

    db.refresh(expired_res)
    db.refresh(sample_trip_seat)
    assert expired_res.status == "EXPIRED"
    assert sample_trip_seat.status == "AVAILABLE"

    attempts = db.execute(
        select(PaymentAttempt).where(PaymentAttempt.reservation_id == expired_res.id)
    ).scalars().all()
    assert len(attempts) == 1
    assert attempts[0].status == "REJECTED_EXPIRED"


def test_post_cancel_endpoint_parity(
    client: TestClient,
    sample_trip: Trip,
    sample_seat: Seat,
    sample_trip_seat: TripSeat,
    auth_headers,
):
    hold = client.post(
        "/api/v1/reservations",
        headers=auth_headers,
        json={
            "tripId": str(sample_trip.id),
            "seatId": str(sample_seat.id),
        },
    )
    assert hold.status_code == 201
    ref = hold.json()["reservationId"]

    cancel = client.post(f"/api/v1/reservations/{ref}/cancel", headers=auth_headers)
    assert cancel.status_code == 200
    assert cancel.json()["success"] is True

    detail = client.get(f"/api/v1/reservations/{ref}", headers=auth_headers).json()
    assert detail["status"] == "CANCELLED"


def test_transaction_rollback_leaves_no_partial_claim(db: Session, sample_user: User, sample_trip: Trip, sample_seat: Seat, sample_trip_seat: TripSeat):
    try:
        with db.begin_nested():
            sample_trip_seat.status = "HELD"
            db.add(
                Reservation(
                    reservation_reference=f"SL-RB-{uuid.uuid4().hex[:8]}",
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
            )
            db.flush()
            raise RuntimeError("Simulated mid-booking failure before commit")
    except RuntimeError:
        pass

    db.refresh(sample_trip_seat)
    assert sample_trip_seat.status == "AVAILABLE"
    count = db.execute(
        select(text("COUNT(*)")).select_from(Reservation).where(
            Reservation.trip_id == sample_trip.id,
            Reservation.seat_id == sample_seat.id,
        )
    ).scalar_one()
    assert count == 0


def test_expiry_worker_batch_idempotent_and_preserves_confirmed():
    setup = TestingSessionLocal()
    trip_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    seat_exp_id = uuid.uuid4()
    seat_conf_id = uuid.uuid4()
    user_id = uuid.uuid4()

    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    try:
        setup.add(User(id=user_id, full_name="Worker Test", email=f"wrk-{uuid.uuid4().hex[:6]}@example.com"))
        setup.add(
            Trip(
                id=trip_id,
                train_number=f"WK-{trip_id.hex[:4]}",
                train_name="Worker Express",
                origin_station_code="NDLS",
                destination_station_code="MMCT",
                departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
                arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
                travel_date=datetime(2026, 11, 10).date(),
                base_fare=Decimal("1100.00"),
                currency="INR",
            )
        )
        setup.add(
            Coach(
                id=coach_id, trip_id=trip_id, coach_code="B2", travel_class="2A",
                capacity=48, rows=8, columns_per_row=6, layout_pattern="2-aisle-2-side-2",
            )
        )
        setup.add_all([
            Seat(id=seat_exp_id, coach_id=coach_id, seat_number="1E", row_number=1, column_code="E", berth_classification="SIDE_LOWER"),
            Seat(id=seat_conf_id, coach_id=coach_id, seat_number="1A", row_number=1, column_code="A", berth_classification="WINDOW"),
        ])
        setup.flush()
        setup.add_all([
            TripSeat(trip_id=trip_id, seat_id=seat_exp_id, status="HELD", held_expires_at=past, fare_surcharge=Decimal("50.00")),
            TripSeat(trip_id=trip_id, seat_id=seat_conf_id, status="BOOKED", held_expires_at=None, fare_surcharge=Decimal("50.00")),
        ])
        setup.flush()
        exp_ref = f"SL-WRK-EXP-{uuid.uuid4().hex[:6]}"
        conf_ref = f"SL-WRK-CONF-{uuid.uuid4().hex[:6]}"
        setup.add_all([
            Reservation(
                reservation_reference=exp_ref, user_id=user_id, trip_id=trip_id, seat_id=seat_exp_id,
                status="HELD", hold_expiration_timestamp=past,
                base_fare=Decimal("1100.00"), seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"), service_charge=Decimal("100.00"), total_amount=Decimal("1300.00"),
            ),
            Reservation(
                reservation_reference=conf_ref, user_id=user_id, trip_id=trip_id, seat_id=seat_conf_id,
                status="CONFIRMED", confirmation_timestamp=past,
                base_fare=Decimal("1100.00"), seat_surcharge=Decimal("50.00"),
                reservation_fee=Decimal("50.00"), service_charge=Decimal("100.00"), total_amount=Decimal("1300.00"),
            ),
        ])
        setup.commit()
    finally:
        setup.close()

    try:
        count1 = expire_batch(session_factory=TestingSessionLocal, limit=50)
        assert count1 >= 1

        # Second run is a clean idempotent no-op for the already expired hold
        count2 = expire_batch(session_factory=TestingSessionLocal, limit=50)
        assert count2 == 0

        verify = TestingSessionLocal()
        try:
            r_exp = verify.execute(select(Reservation).where(Reservation.reservation_reference == exp_ref)).scalar_one()
            r_conf = verify.execute(select(Reservation).where(Reservation.reservation_reference == conf_ref)).scalar_one()
            ts_exp = verify.execute(select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_exp_id)).scalar_one()
            ts_conf = verify.execute(select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_conf_id)).scalar_one()

            assert r_exp.status == "EXPIRED"
            assert ts_exp.status == "AVAILABLE"
            assert r_conf.status == "CONFIRMED"
            assert ts_conf.status == "BOOKED"
        finally:
            verify.close()
    finally:
        cleanup = TestingSessionLocal()
        try:
            cleanup.execute(text("DELETE FROM outbox_events WHERE aggregate_id LIKE 'SL-WRK-%'"))
            cleanup.execute(text("DELETE FROM reservations WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trip_seats WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM seats WHERE coach_id = :c"), {"c": coach_id})
            cleanup.execute(text("DELETE FROM coaches WHERE trip_id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM trips WHERE id = :t"), {"t": trip_id})
            cleanup.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            cleanup.commit()
        finally:
            cleanup.close()


def test_outbox_worker_publishes_and_retries_transient_failures():
    setup = TestingSessionLocal()
    agg_ok = f"SL-OB-OK-{uuid.uuid4().hex[:6]}"
    agg_fail = f"SL-OB-FAIL-{uuid.uuid4().hex[:6]}"
    try:
        setup.add_all([
            OutboxEvent(event_type="RESERVATION_HELD", aggregate_id=agg_ok, payload={"ok": True}, processing_status="PENDING"),
            OutboxEvent(event_type="RESERVATION_HELD", aggregate_id=agg_fail, payload={"ok": False}, processing_status="PENDING"),
        ])
        setup.commit()
    finally:
        setup.close()

    fail_first = {"seen": False}

    def flaky_handler(event: OutboxEvent) -> None:
        if event.aggregate_id == agg_fail and not fail_first["seen"]:
            fail_first["seen"] = True
            raise RuntimeError("Transient local handler error")

    try:
        stats1 = process_outbox_batch(session_factory=TestingSessionLocal, limit=50, handler=flaky_handler)
        assert stats1["failed"] >= 1
        assert stats1["published"] >= 1

        # Retry succeeds on second batch
        stats2 = process_outbox_batch(session_factory=TestingSessionLocal, limit=50, handler=flaky_handler)
        assert stats2["published"] >= 1
        assert stats2["failed"] == 0

        verify = TestingSessionLocal()
        try:
            ev_ok = verify.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == agg_ok)).scalar_one()
            ev_fail = verify.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == agg_fail)).scalar_one()
            assert ev_ok.processing_status == "PUBLISHED"
            assert ev_fail.processing_status == "PUBLISHED"
            assert ev_fail.retry_count == 1
        finally:
            verify.close()
    finally:
        cleanup = TestingSessionLocal()
        try:
            cleanup.execute(text("DELETE FROM outbox_events WHERE aggregate_id IN (:a, :b)"), {"a": agg_ok, "b": agg_fail})
            cleanup.commit()
        finally:
            cleanup.close()
