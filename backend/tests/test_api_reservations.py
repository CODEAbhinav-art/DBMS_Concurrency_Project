import pytest
import uuid
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models.trip import Trip
from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip_seat import TripSeat
from app.db.models.reservation import Reservation
from app.db.models.user import User


def test_demo_reservations_list_is_available(client, auth_headers):
    response = client.get('/api/v1/reservations', headers=auth_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_failed_simulated_payment_does_not_confirm(client, sample_trip, sample_seat, sample_trip_seat, auth_headers):
    response = client.post('/api/v1/reservations', headers=auth_headers, json={
        'tripId': str(sample_trip.id), 'seatId': str(sample_seat.id),
    })
    assert response.status_code == 201
    reference = response.json()['reservationId']
    failed = client.post(f'/api/v1/reservations/{reference}/confirm', headers=auth_headers, json={'paymentOutcome': 'FAILURE'})
    assert failed.status_code == 402
    assert client.get(f'/api/v1/reservations/{reference}', headers=auth_headers).json()['status'] == 'HELD'


def test_stale_hold_cannot_release_or_confirm_other_inventory(
    client, sample_trip, sample_seat, sample_trip_seat, sample_user, db, auth_headers
):
    expiry = datetime.now(timezone.utc) + timedelta(minutes=5)
    stale = Reservation(
        reservation_reference=f"SL-STALE-{uuid.uuid4().hex[:12]}",
        user_id=sample_user.id, trip_id=sample_trip.id, seat_id=sample_seat.id,
        status="HELD", hold_expiration_timestamp=expiry,
        base_fare=Decimal("1100"), seat_surcharge=Decimal("50"),
        reservation_fee=Decimal("50"), service_charge=Decimal("100"),
        total_amount=Decimal("1300"),
    )
    db.add(stale)
    sample_trip_seat.status = "HELD"
    sample_trip_seat.held_expires_at = expiry + timedelta(minutes=1)
    db.flush()
    for method, path in [(client.delete, f"/api/v1/reservations/{stale.reservation_reference}"),
                         (client.post, f"/api/v1/reservations/{stale.reservation_reference}/confirm")]:
        response = method(path, headers=auth_headers)
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "INVENTORY_STATE_MISMATCH"
    db.refresh(sample_trip_seat)
    assert sample_trip_seat.status == "HELD"
    assert sample_trip_seat.held_expires_at == expiry + timedelta(minutes=1)


def test_create_and_confirm_reservation_lifecycle(
    client: TestClient, sample_trip: Trip, sample_coach: Coach, sample_seat: Seat, sample_trip_seat: TripSeat, auth_headers
):
    """
    Test complete booking lifecycle:
    1. Hold creation -> 201 Created (total = base 1100 + berth 50 + res 50 + service 100 = 1300).
    2. Confirm hold -> 200 OK (status = CONFIRMED, inventory = BOOKED).
    3. Re-attempt hold on booked seat -> 409 Conflict.
    4. Attempt cancellation of confirmed reservation -> 400 Bad Request.
    """
    payload = {
        "tripId": str(sample_trip.id),
        "seatId": str(sample_seat.id),
        "seatNumber": "1E",
        "coachCode": "B2",
        "passenger": {
            "fullName": "Arjun Mehta",
            "email": "arjun.mehta@example.com",
            "phoneNumber": "+91 98765 43210",
        },
    }

    # Step 1: Create hold
    res_hold = client.post("/api/v1/reservations", json=payload, headers={**auth_headers, "Idempotency-Key": "lifecycle-key-1"})
    assert res_hold.status_code == 201
    hold_data = res_hold.json()
    ref = hold_data["reservationId"]
    assert hold_data["status"] == "HELD"
    assert hold_data["totalFare"] == 1300.0
    assert hold_data["seatPosition"] == "SIDE_LOWER"

    # Step 2: Confirm hold
    res_confirm = client.post(f"/api/v1/reservations/{ref}/confirm", headers=auth_headers)
    assert res_confirm.status_code == 200
    confirm_data = res_confirm.json()
    assert confirm_data["status"] == "CONFIRMED"
    assert confirm_data["confirmedAt"] is not None
    assert confirm_data["fareBreakdown"]["total"] == 1300.0

    # Step 3: Re-attempt hold on now-booked seat -> 409 Conflict
    res_conflict = client.post("/api/v1/reservations", json=payload, headers={**auth_headers, "Idempotency-Key": "lifecycle-key-2"})
    assert res_conflict.status_code == 409
    assert res_conflict.json()["detail"]["code"] == "SEAT_UNAVAILABLE"

    # Step 4: Attempt cancellation of confirmed reservation -> 400 Bad Request
    res_del = client.delete(f"/api/v1/reservations/{ref}", headers=auth_headers)
    assert res_del.status_code == 400
    assert res_del.json()["detail"]["code"] == "CONFIRMED_RESERVATION_CANNOT_BE_RELEASED"


def test_hold_cancellation_and_inventory_release(
    client: TestClient, sample_trip: Trip, sample_coach: Coach, sample_seat: Seat, sample_trip_seat: TripSeat, auth_headers
):
    """
    Test hold cancellation:
    1. Place hold on seat -> 201 Created.
    2. Cancel hold -> 200 OK.
    3. Verify seat is released and can be reserved again.
    """
    payload = {
        "tripId": str(sample_trip.id),
        "seatId": str(sample_seat.id),
        "seatNumber": "1E",
        "coachCode": "B2",
        "passenger": {
            "fullName": "Priya Sharma",
            "email": "priya.sharma@example.com",
        },
    }

    res_hold = client.post("/api/v1/reservations", json=payload, headers=auth_headers)
    assert res_hold.status_code == 201
    ref = res_hold.json()["reservationId"]

    # Cancel hold
    res_cancel = client.delete(f"/api/v1/reservations/{ref}", headers=auth_headers)
    assert res_cancel.status_code == 200
    assert res_cancel.json()["success"] is True

    # Check seat is available again and can be held
    res_hold_again = client.post("/api/v1/reservations", json=payload, headers=auth_headers)
    assert res_hold_again.status_code == 201


def test_reject_disabled_seat(
    client: TestClient, sample_trip: Trip, sample_seat: Seat, sample_trip_seat: TripSeat, db: Session, auth_headers
):
    """Verify attempting to hold a DISABLED seat returns 409 Conflict."""
    sample_trip_seat.status = "DISABLED"
    db.flush()

    payload = {
        "tripId": str(sample_trip.id),
        "seatId": str(sample_seat.id),
        "passenger": {"fullName": "Test User", "email": "test@example.com"},
    }
    res = client.post("/api/v1/reservations", json=payload, headers=auth_headers)
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "SEAT_UNAVAILABLE"


def test_idempotency_replay_and_mismatch_rejection(
    client: TestClient, sample_trip: Trip, sample_seat: Seat, sample_trip_seat: TripSeat, auth_headers
):
    """
    Test Idempotency:
    - Same Idempotency-Key + same payload: replays original response (201).
    - Same Idempotency-Key + different payload: returns 422 Unprocessable Content.
    """
    idemp_key = f"idemp-{uuid.uuid4()}"
    payload1 = {
        "tripId": str(sample_trip.id),
        "seatId": str(sample_seat.id),
        "seatNumber": "1E",
        "passenger": {"fullName": "Arjun Mehta", "email": "arjun.mehta@example.com"},
    }

    # Request 1: initial hold creation
    res1 = client.post("/api/v1/reservations", json=payload1, headers={**auth_headers, "Idempotency-Key": idemp_key})
    assert res1.status_code == 201
    ref1 = res1.json()["reservationId"]

    # Request 2: exact replay with same key and payload
    res2 = client.post("/api/v1/reservations", json=payload1, headers={**auth_headers, "Idempotency-Key": idemp_key})
    assert res2.status_code == 201
    assert res2.json()["reservationId"] == ref1

    # Request 3: same key with altered passenger name -> 422
    payload_altered = {**payload1, "passenger": {"fullName": "Different Name", "email": "arjun.mehta@example.com"}}
    res3 = client.post("/api/v1/reservations", json=payload_altered, headers={**auth_headers, "Idempotency-Key": idemp_key})
    assert res3.status_code == 422
    assert res3.json()["detail"]["code"] == "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH"


def test_lazy_expiration_on_new_hold(
    client: TestClient,
    sample_trip: Trip,
    sample_seat: Seat,
    sample_trip_seat: TripSeat,
    sample_user: User,
    db: Session,
    auth_headers,
):
    """
    Test safe lazy expiry during a new hold request:
    When an expired HELD reservation exists, a new hold request detects the expiry,
    transitions the old reservation to EXPIRED, releases inventory, and creates the new hold.
    """
    past_time = datetime.now(timezone.utc) - timedelta(minutes=15)
    old_res = Reservation(
        reservation_reference="SL-OLD-EXPIRED-TEST",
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
        created_at=past_time - timedelta(minutes=10),
    )
    db.add(old_res)
    sample_trip_seat.status = "HELD"
    sample_trip_seat.held_expires_at = past_time
    db.flush()

    # New user requests hold on the seat
    payload = {
        "tripId": str(sample_trip.id),
        "seatId": str(sample_seat.id),
        "passenger": {"fullName": "New Passenger", "email": "new.passenger@example.com"},
    }
    res_new = client.post("/api/v1/reservations", json=payload, headers=auth_headers)
    assert res_new.status_code == 201
    new_data = res_new.json()
    assert new_data["status"] == "HELD"
    assert new_data["reservationId"] != "SL-OLD-EXPIRED-TEST"

    # Verify old reservation was transitioned to EXPIRED
    db.refresh(old_res)
    assert old_res.status == "EXPIRED"


def test_confirmation_after_expiration_returns_410(
    client: TestClient,
    sample_trip: Trip,
    sample_seat: Seat,
    sample_trip_seat: TripSeat,
    sample_user: User,
    db: Session,
    auth_headers,
):
    """
    Test confirming an expired hold:
    Must transition reservation to EXPIRED, release inventory to AVAILABLE, and return HTTP 410 Gone.
    """
    past_time = datetime.now(timezone.utc) - timedelta(minutes=5)
    expired_res = Reservation(
        reservation_reference="SL-EXPIRED-CONFIRM-TEST",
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
        created_at=past_time - timedelta(minutes=10),
    )
    db.add(expired_res)
    sample_trip_seat.status = "HELD"
    sample_trip_seat.held_expires_at = past_time
    db.flush()

    # Attempt to confirm expired hold
    res = client.post("/api/v1/reservations/SL-EXPIRED-CONFIRM-TEST/confirm", headers=auth_headers)
    assert res.status_code == 410
    assert res.json()["detail"]["code"] == "HOLD_EXPIRED"

    # Verify database state
    db.refresh(expired_res)
    db.refresh(sample_trip_seat)
    assert expired_res.status == "EXPIRED"
    assert sample_trip_seat.status == "AVAILABLE"
