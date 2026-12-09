"""
PostgreSQL-backed tests for SeatLock Admin RBAC, Master Data Management,
Route & Stop Validation, Schedule Generation, Coach/Seat Maintenance,
Fare Rules, Admin Booking Cancellation, and End-to-End Admin -> Passenger Workflow.
"""
from datetime import date
from decimal import Decimal
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models.coach_class import CoachClass, FareRule
from app.services.seed_railway import seed_railway_master_and_runs


@pytest.fixture
def seeded_network(db):
    seed_railway_master_and_runs(db, run_dates=[date(2026, 11, 10)])
    db.flush()
    return True


def test_admin_rbac_enforcement(
    client: TestClient,
    auth_headers: dict[str, str],
    operator_headers: dict[str, str],
    admin_headers: dict[str, str],
    seeded_network,
):
    # Unauthenticated -> 401
    assert client.get("/api/v1/admin/dashboard").status_code == 401
    assert client.post("/api/v1/admin/stations", json={}).status_code == 401

    # Ordinary CUSTOMER -> 403
    r_cust = client.get("/api/v1/admin/dashboard", headers=auth_headers)
    assert r_cust.status_code == 403
    assert r_cust.json()["detail"]["code"] == "ADMIN_ROLE_REQUIRED"

    assert (
        client.post(
            "/api/v1/admin/stations",
            headers=auth_headers,
            json={"stationCode": "JP", "stationName": "Jaipur", "city": "Jaipur", "state": "Rajasthan"},
        ).status_code
        == 403
    )

    # OPERATOR (non-ADMIN) -> 403 on /admin/*
    assert client.get("/api/v1/admin/dashboard", headers=operator_headers).status_code == 403

    # ADMIN -> 200
    dash = client.get("/api/v1/admin/dashboard", headers=admin_headers)
    assert dash.status_code == 200
    body = dash.json()
    assert body["totalStations"] >= 12
    assert body["totalTrains"] >= 5
    assert body["activeRoutes"] >= 5
    assert body["scheduledRuns"] >= 5
    assert body["totalCoaches"] >= 1


def test_station_and_train_crud_and_duplicates(client: TestClient, admin_headers, seeded_network):
    code = f"ST{uuid.uuid4().hex[:4].upper()}"
    r_create = client.post(
        "/api/v1/admin/stations",
        headers=admin_headers,
        json={"stationCode": code, "stationName": "Test Junction", "city": "TestCity", "state": "Gujarat"},
    )
    assert r_create.status_code == 201
    st_id = r_create.json()["stationId"]

    # Duplicate station code -> 409
    r_dup = client.post(
        "/api/v1/admin/stations",
        headers=admin_headers,
        json={"stationCode": code, "stationName": "Dup Junction", "city": "Other", "state": "Gujarat"},
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["detail"]["code"] == "DUPLICATE_STATION_CODE"

    # Edit & deactivate
    assert (
        client.put(
            f"/api/v1/admin/stations/{st_id}",
            headers=admin_headers,
            json={"stationCode": code, "stationName": "Renamed Junction", "city": "TestCity", "state": "Gujarat", "isActive": True},
        ).status_code
        == 200
    )
    r_deact = client.patch(f"/api/v1/admin/stations/{st_id}/status", headers=admin_headers, json={"isActive": False})
    assert r_deact.status_code == 200
    assert r_deact.json()["isActive"] is False

    # Train creation + duplicate rejection
    t_num = f"9{uuid.uuid4().int % 8999 + 1000}"
    r_train = client.post(
        "/api/v1/admin/trains",
        headers=admin_headers,
        json={"trainNumber": t_num, "trainName": "Admin Express", "trainType": "SUPERFAST"},
    )
    assert r_train.status_code == 201
    assert (
        client.post(
            "/api/v1/admin/trains",
            headers=admin_headers,
            json={"trainNumber": t_num, "trainName": "Dup Express", "trainType": "EXPRESS"},
        ).status_code
        == 409
    )


def test_route_validation_and_invalid_route_prevention(client: TestClient, admin_headers, seeded_network):
    stations = client.get("/api/v1/admin/stations", headers=admin_headers).json()
    s_ndls = next(s for s in stations if s["stationCode"] == "NDLS")["stationId"]
    s_kota = next(s for s in stations if s["stationCode"] == "KOTA")["stationId"]
    s_mmct = next(s for s in stations if s["stationCode"] == "MMCT")["stationId"]

    t_res = client.post(
        "/api/v1/admin/trains",
        headers=admin_headers,
        json={"trainNumber": f"8{uuid.uuid4().int % 8999 + 1000}", "trainName": "Validation Special", "trainType": "EXPRESS"},
    )
    train_id = t_res.json()["trainId"]

    # Duplicate station on route -> 400
    r_dup_st = client.post(
        "/api/v1/admin/routes",
        headers=admin_headers,
        json={
            "trainId": train_id,
            "routeCode": "BAD-1",
            "effectiveFrom": "2026-01-01",
            "stops": [
                {"stationId": s_ndls, "stopSequence": 1, "departureTime": "08:00", "distanceFromOrigin": 0},
                {"stationId": s_ndls, "stopSequence": 2, "arrivalTime": "12:00", "distanceFromOrigin": 200},
            ],
        },
    )
    assert r_dup_st.status_code == 400

    # Decreasing distance -> 400
    r_bad_dist = client.post(
        "/api/v1/admin/routes",
        headers=admin_headers,
        json={
            "trainId": train_id,
            "routeCode": "BAD-2",
            "effectiveFrom": "2026-01-01",
            "stops": [
                {"stationId": s_ndls, "stopSequence": 1, "departureTime": "08:00", "distanceFromOrigin": 0},
                {"stationId": s_kota, "stopSequence": 2, "arrivalTime": "12:00", "departureTime": "12:10", "distanceFromOrigin": 465},
                {"stationId": s_mmct, "stopSequence": 3, "arrivalTime": "18:00", "distanceFromOrigin": 300},
            ],
        },
    )
    assert r_bad_dist.status_code == 400


def test_full_admin_to_passenger_workflow_and_seat_maintenance(
    client: TestClient,
    admin_headers: dict[str, str],
    auth_headers: dict[str, str],
    db,
    seeded_network,
):
    # 1. Admin creates a brand new intermediate station (ADI - Ahmedabad)
    r_adi = client.post(
        "/api/v1/admin/stations",
        headers=admin_headers,
        json={"stationCode": "ADI", "stationName": "Ahmedabad Junction", "city": "Ahmedabad", "state": "Gujarat"},
    )
    assert r_adi.status_code == 201
    adi_id = r_adi.json()["stationId"]

    stations = client.get("/api/v1/admin/stations", headers=admin_headers).json()
    ndls_id = next(s for s in stations if s["stationCode"] == "NDLS")["stationId"]
    mmct_id = next(s for s in stations if s["stationCode"] == "MMCT")["stationId"]

    # 2. Admin creates a brand new train
    train_num = "12999"
    r_train = client.post(
        "/api/v1/admin/trains",
        headers=admin_headers,
        json={
            "trainNumber": train_num,
            "trainName": "Sabarmati Admin Express",
            "trainType": "SUPERFAST",
            "operatingDays": [0, 1, 2, 3, 4, 5, 6],
        },
    )
    assert r_train.status_code == 201
    train_id = r_train.json()["trainId"]

    # 3. Admin creates directional route: NDLS -> ADI -> MMCT (overnight!)
    r_route = client.post(
        "/api/v1/admin/routes",
        headers=admin_headers,
        json={
            "trainId": train_id,
            "routeCode": "12999-UP-2026",
            "effectiveFrom": "2026-01-01",
            "stops": [
                {
                    "stationId": ndls_id,
                    "stopSequence": 1,
                    "departureTime": "18:00",
                    "arrivalDayOffset": 0,
                    "departureDayOffset": 0,
                    "distanceFromOrigin": 0,
                },
                {
                    "stationId": adi_id,
                    "stopSequence": 2,
                    "arrivalTime": "05:30",
                    "departureTime": "05:45",
                    "arrivalDayOffset": 1,
                    "departureDayOffset": 1,
                    "distanceFromOrigin": 930,
                },
                {
                    "stationId": mmct_id,
                    "stopSequence": 3,
                    "arrivalTime": "12:15",
                    "arrivalDayOffset": 1,
                    "departureDayOffset": 1,
                    "distanceFromOrigin": 1422,
                },
            ],
        },
    )
    assert r_route.status_code == 201
    route_id = r_route.json()["routeId"]

    # 4. Admin creates coach B1 (2A, 48 seats) on the train
    r_coach = client.post(
        "/api/v1/admin/coaches",
        headers=admin_headers,
        json={"trainId": train_id, "classCode": "2A", "coachCode": "B1", "coachPosition": 1, "generateDefaultSeats": True},
    )
    assert r_coach.status_code == 201
    assert r_coach.json()["seatCount"] == 48

    # 5. Admin generates dated run for 2026-12-20 (+ verifies duplicate prevention on re-run)
    r_gen = client.post(
        "/api/v1/admin/schedules/generate",
        headers=admin_headers,
        json={"routeId": route_id, "startDate": "2026-12-20", "endDate": "2026-12-20"},
    )
    assert r_gen.status_code == 201
    assert r_gen.json()["createdCount"] == 1
    assert r_gen.json()["skippedExistingCount"] == 0
    run_id = r_gen.json()["runs"][0]["trainRunId"]
    assert r_gen.json()["runs"][0]["runSeatCount"] == 48

    r_gen_dup = client.post(
        "/api/v1/admin/schedules/generate",
        headers=admin_headers,
        json={"routeId": route_id, "startDate": "2026-12-20", "endDate": "2026-12-20"},
    )
    assert r_gen_dup.status_code == 201
    assert r_gen_dup.json()["createdCount"] == 0
    assert r_gen_dup.json()["skippedExistingCount"] == 1

    # Route already has runs -> unconfirmed stop edit rejected (409)
    assert (
        client.put(
            f"/api/v1/admin/routes/{route_id}/stops",
            headers=admin_headers,
            json={
                "stops": [
                    {"stationId": ndls_id, "stopSequence": 1, "departureTime": "18:00", "distanceFromOrigin": 0},
                    {"stationId": mmct_id, "stopSequence": 2, "arrivalTime": "12:15", "arrivalDayOffset": 1, "departureDayOffset": 1, "distanceFromOrigin": 1422},
                ],
                "confirmModifyWithRuns": False,
            },
        ).status_code
        == 409
    )

    # 6. Passenger searches NDLS -> ADI on 2026-12-20 and finds new train 12999!
    r_search = client.get("/api/v1/trains/search?from=NDLS&to=ADI&date=2026-12-20")
    assert r_search.status_code == 200
    found = [t for t in r_search.json() if t["trainNumber"] == train_num]
    assert len(found) == 1
    assert found[0]["distanceKm"] == 930
    assert found[0]["classes"][0]["availableSeats"] == 48

    # 7. Passenger books seat B1-1 from NDLS -> ADI and confirms payment
    avail = client.get(f"/api/v1/train-runs/{run_id}/availability?from=NDLS&to=ADI&travelClass=2A").json()
    b1_1_id = avail["coaches"][0]["seats"][0]["runSeatId"]
    b1_2_id = avail["coaches"][0]["seats"][1]["runSeatId"]

    r_hold = client.post(
        "/api/v1/bookings",
        headers=auth_headers,
        json={
            "trainRunId": run_id,
            "fromStationCode": "NDLS",
            "toStationCode": "ADI",
            "classCode": "2A",
            "passengers": [{"fullName": "Workflow Passenger", "age": 31, "gender": "MALE"}],
            "preferredRunSeatIds": [b1_1_id],
        },
    )
    assert r_hold.status_code == 201
    pnr = r_hold.json()["pnr"]
    original_total = Decimal(str(r_hold.json()["fareBreakdown"]["totalAmount"]))

    assert client.post(f"/api/v1/bookings/{pnr}/confirm", headers=auth_headers, json={"paymentMethod": "UPI"}).status_code == 200

    # 8. Admin updates 2A fare rule -> old booking retains its original fare snapshot!
    fares = client.get("/api/v1/admin/fares", headers=admin_headers).json()
    fare_2a = next(f for f in fares if f["classCode"] == "2A")
    assert (
        client.put(
            f"/api/v1/admin/fares/{fare_2a['fareRuleId']}",
            headers=admin_headers,
            json={
                "baseFare": 450,
                "farePerKm": 2.25,
                "reservationCharge": 50,
                "serviceCharge": 100,
                "effectiveFrom": fare_2a["effectiveFrom"],
            },
        ).status_code
        == 200
    )

    # Admin retrieves PNR and confirms fare snapshot did NOT change
    r_admin_pnr = client.get(f"/api/v1/admin/bookings/{pnr}", headers=admin_headers)
    assert r_admin_pnr.status_code == 200
    assert Decimal(str(r_admin_pnr.json()["fareBreakdown"]["totalAmount"])) == original_total

    # RunSeat maintenance: disabling occupied b1_1_id fails 409, disabling free b1_2_id succeeds
    assert (
        client.patch(
            f"/api/v1/admin/run-seats/{b1_1_id}/status",
            headers=admin_headers,
            json={"isEnabled": False},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/admin/run-seats/{b1_2_id}/status",
            headers=admin_headers,
            json={"isEnabled": False},
        ).status_code
        == 200
    )
    avail_after_disable = client.get(f"/api/v1/train-runs/{run_id}/availability?from=NDLS&to=ADI&travelClass=2A").json()
    assert avail_after_disable["disabledSeats"] == 1
    assert avail_after_disable["availableSeats"] == 46

    # 9. Admin cancels booking -> releases B1-1 cleanly
    r_cancel = client.post(f"/api/v1/admin/bookings/{pnr}/cancel", headers=admin_headers)
    assert r_cancel.status_code == 200
    assert r_cancel.json()["bookingStatus"] == "CANCELLED"
    avail_after_cancel = client.get(f"/api/v1/train-runs/{run_id}/availability?from=NDLS&to=ADI&travelClass=2A").json()
    assert avail_after_cancel["availableSeats"] == 47
