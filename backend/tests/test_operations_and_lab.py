from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip import Trip
from app.db.models.trip_seat import TripSeat


def test_operations_overview_and_maintenance_toggle(
    client: TestClient,
    sample_trip: Trip,
    sample_coach: Coach,
    sample_seat: Seat,
    sample_trip_seat: TripSeat,
    operator_headers,
    auth_headers,
):
    overview = client.get("/api/v1/operations/overview", headers=operator_headers)
    assert overview.status_code == 200
    data = overview.json()
    assert data["invariants"]["duplicateActiveReservations"] == 0
    assert data["invariants"]["isHealthy"] is True
    assert data["inventorySummary"]["total"] >= 1

    # Toggle AVAILABLE -> DISABLED
    disable_res = client.patch(
        f"/api/v1/operations/seats/{sample_trip.id}/{sample_seat.id}/status",
        headers=operator_headers,
        json={"status": "DISABLED"},
    )
    assert disable_res.status_code == 200
    assert disable_res.json()["status"] == "DISABLED"

    # Attempt to hold DISABLED seat fails with 409
    hold_attempt = client.post(
        "/api/v1/reservations",
        headers=auth_headers,
        json={
            "tripId": str(sample_trip.id),
            "seatId": str(sample_seat.id),
        },
    )
    assert hold_attempt.status_code == 409

    # Restore DISABLED -> AVAILABLE
    restore_res = client.patch(
        f"/api/v1/operations/seats/{sample_trip.id}/{sample_seat.id}/status",
        headers=operator_headers,
        json={"status": "AVAILABLE"},
    )
    assert restore_res.status_code == 200
    assert restore_res.json()["status"] == "AVAILABLE"


def test_operations_maintenance_rejects_held_seat(
    client: TestClient,
    sample_trip: Trip,
    sample_seat: Seat,
    sample_trip_seat: TripSeat,
    db: Session,
    operator_headers,
):
    sample_trip_seat.status = "HELD"
    db.flush()

    res = client.patch(
        f"/api/v1/operations/seats/{sample_trip.id}/{sample_seat.id}/status",
        headers=operator_headers,
        json={"status": "DISABLED"},
    )
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "SEAT_IN_USE"


def test_operations_manual_workers(client: TestClient, operator_headers):
    r_exp = client.post("/api/v1/operations/workers/expire", headers=operator_headers)
    assert r_exp.status_code == 200
    assert r_exp.json()["action"] == "expiry_worker"

    r_out = client.post("/api/v1/operations/workers/outbox", headers=operator_headers)
    assert r_out.status_code == 200
    assert r_out.json()["action"] == "outbox_worker"
