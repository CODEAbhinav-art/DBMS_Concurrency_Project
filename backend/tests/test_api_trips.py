import pytest
from fastapi.testclient import TestClient
from app.db.models.trip import Trip
from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip_seat import TripSeat


def test_list_trips_exact_and_city_filtering(client: TestClient, sample_trip: Trip):
    """
    Test GET /api/v1/trips:
    Verifies exact station filtering and city grouping.
    """
    # 1. Fetch all
    res = client.get("/api/v1/trips")
    assert res.status_code == 200
    trips = res.json()
    assert len(trips) >= 1

    # 2. Exact station search
    res_exact = client.get("/api/v1/trips?origin=NDLS&destination=MMCT")
    assert res_exact.status_code == 200
    for t in res_exact.json():
        assert t["origin"]["code"] == "NDLS"
        assert t["destination"]["code"] == "MMCT"

    # 3. City-wide search
    res_city = client.get("/api/v1/trips?origin=ALL_DEL")
    assert res_city.status_code == 200


def test_get_trip_by_id(client: TestClient, sample_trip: Trip):
    """Test GET /api/v1/trips/{id}"""
    res = client.get(f"/api/v1/trips/{sample_trip.id}")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == str(sample_trip.id)
    assert data["tripNumber"] == sample_trip.train_number
    assert data["baseFare"] == float(sample_trip.base_fare)

    # 404 for non-existent trip
    res_404 = client.get("/api/v1/trips/00000000-0000-0000-0000-000000000000")
    assert res_404.status_code == 404


def test_get_coaches_by_trip(client: TestClient, sample_trip: Trip, sample_coach: Coach):
    """Test GET /api/v1/trips/{id}/coaches"""
    res = client.get(f"/api/v1/trips/{sample_trip.id}/coaches")
    assert res.status_code == 200
    coaches = res.json()
    assert len(coaches) >= 1
    c = coaches[0]
    assert c["code"] == "B2"
    assert c["totalSeats"] == 48
    assert c["layoutPattern"] == "2-aisle-2-side-2"


def test_get_seats_by_coach(
    client: TestClient, sample_trip: Trip, sample_coach: Coach, sample_seat: Seat, sample_trip_seat: TripSeat
):
    """Test GET /api/v1/trips/{id}/seats?coachId=..."""
    res = client.get(f"/api/v1/trips/{sample_trip.id}/seats?coachId={sample_coach.id}")
    assert res.status_code == 200
    seats = res.json()
    assert len(seats) >= 1
    s = seats[0]
    assert s["seatNumber"] == "1E"
    assert s["position"] == "SIDE_LOWER"
    assert s["inventoryStatus"] == "AVAILABLE"
    assert s["priceModifier"] == 50.0
