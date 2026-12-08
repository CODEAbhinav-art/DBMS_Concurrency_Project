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


def test_concurrency_lab_hot_seat_and_comparison(client: TestClient, auth_headers):
    # Single hot-seat race with 15 threads
    hot_res = client.post(
        "/api/v1/concurrency/simulate",
        headers=auth_headers,
        json={"mode": "hot_seat", "strategy": "select_for_update", "concurrency": 15, "seatCount": 1},
    )
    assert hot_res.status_code == 200
    hot_data = hot_res.json()
    assert hot_data["invariantPassed"] is True
    assert len(hot_data["results"]) == 1
    assert hot_data["results"][0]["successCount"] == 1
    assert hot_data["results"][0]["conflictCount"] == 14
    assert hot_data["results"][0]["duplicateActiveReservations"] == 0

    # Idempotency storm with 10 threads sharing one key
    storm_res = client.post(
        "/api/v1/concurrency/simulate",
        headers=auth_headers,
        json={"mode": "idempotency_storm", "strategy": "conditional_update", "concurrency": 10, "seatCount": 1},
    )
    assert storm_res.status_code == 200
    storm_data = storm_res.json()
    assert storm_data["invariantPassed"] is True
    assert storm_data["results"][0]["uniqueReservationsCreated"] == 1

    # 3-strategy comparison with 10 threads
    cmp_res = client.post(
        "/api/v1/concurrency/simulate",
        headers=auth_headers,
        json={"mode": "compare_strategies", "strategy": "select_for_update", "concurrency": 10, "seatCount": 1},
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["invariantPassed"] is True
    assert len(cmp_data["results"]) == 3
    for strat_result in cmp_data["results"]:
        assert strat_result["duplicateActiveReservations"] == 0
        assert strat_result["inventoryInconsistencies"] == 0
