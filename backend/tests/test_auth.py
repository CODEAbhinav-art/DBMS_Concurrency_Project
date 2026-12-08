import uuid
from fastapi.testclient import TestClient

from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip import Trip
from app.db.models.trip_seat import TripSeat


def test_register_login_me_and_logout_lifecycle(client: TestClient):
    email = f"auth-{uuid.uuid4().hex[:8]}@example.com"

    # 1. Register new account
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Neha Kapoor",
            "email": email,
            "phoneNumber": "+91 98111 22233",
            "password": "StrongPassword@1",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    token1 = reg_data["accessToken"]
    assert reg_data["user"]["email"] == email
    assert reg_data["user"]["role"] == "CUSTOMER"

    # 2. Verify /auth/me with issued token
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token1}"})
    assert me.status_code == 200
    assert me.json()["fullName"] == "Neha Kapoor"

    # 3. Logout revokes session token
    out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token1}"})
    assert out.status_code == 200
    assert out.json()["success"] is True

    me_after = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token1}"})
    assert me_after.status_code == 401

    # 4. Login issues fresh token
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword@1"},
    )
    assert login.status_code == 200
    token2 = login.json()["accessToken"]
    assert token2 != token1
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code == 200


def test_duplicate_email_and_bad_credentials(client: TestClient):
    email = f"dup-{uuid.uuid4().hex[:8]}@example.com"
    r1 = client.post(
        "/api/v1/auth/register",
        json={"fullName": "User One", "email": email, "password": "Password123"},
    )
    assert r1.status_code == 201

    r2 = client.post(
        "/api/v1/auth/register",
        json={"fullName": "User Two", "email": email, "password": "Password123"},
    )
    assert r2.status_code == 409
    assert r2.json()["detail"]["code"] == "EMAIL_ALREADY_REGISTERED"

    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["detail"]["code"] == "INVALID_CREDENTIALS"


def test_unauthenticated_protected_routes_return_401(client: TestClient):
    assert client.get("/api/v1/reservations").status_code == 401
    assert client.post("/api/v1/reservations", json={"tripId": "x", "seatId": "y"}).status_code == 401
    assert client.get("/api/v1/operations/overview").status_code == 401
    assert client.post("/api/v1/concurrency/simulate", json={"mode": "hot_seat"}).status_code == 401


def test_cross_user_reservation_isolation(
    client: TestClient,
    sample_trip: Trip,
    sample_coach: Coach,
    sample_seat: Seat,
    sample_trip_seat: TripSeat,
):
    u1_reg = client.post(
        "/api/v1/auth/register",
        json={"fullName": "User A", "email": f"a-{uuid.uuid4().hex[:6]}@example.com", "password": "Password123"},
    )
    u2_reg = client.post(
        "/api/v1/auth/register",
        json={"fullName": "User B", "email": f"b-{uuid.uuid4().hex[:6]}@example.com", "password": "Password123"},
    )
    h1 = {"Authorization": f"Bearer {u1_reg.json()['accessToken']}"}
    h2 = {"Authorization": f"Bearer {u2_reg.json()['accessToken']}"}

    hold = client.post(
        "/api/v1/reservations",
        headers=h1,
        json={"tripId": str(sample_trip.id), "seatId": str(sample_seat.id)},
    )
    assert hold.status_code == 201
    ref = hold.json()["reservationId"]

    # User B cannot read, confirm, or cancel User A's reservation
    assert client.get(f"/api/v1/reservations/{ref}", headers=h2).status_code == 403
    assert client.post(f"/api/v1/reservations/{ref}/confirm", headers=h2).status_code == 403
    assert client.delete(f"/api/v1/reservations/{ref}", headers=h2).status_code == 403

    # User B's list is empty; User A's list contains the reservation
    assert client.get("/api/v1/reservations", headers=h2).json() == []
    assert len(client.get("/api/v1/reservations", headers=h1).json()) == 1


def test_operator_role_rbac(
    client: TestClient,
    auth_headers: dict[str, str],
    operator_headers: dict[str, str],
):
    # Customer cannot access operations endpoints
    r_cust = client.get("/api/v1/operations/overview", headers=auth_headers)
    assert r_cust.status_code == 403
    assert r_cust.json()["detail"]["code"] == "OPERATOR_ROLE_REQUIRED"

    assert client.post("/api/v1/operations/workers/expire", headers=auth_headers).status_code == 403

    # Operator succeeds
    r_op = client.get("/api/v1/operations/overview", headers=operator_headers)
    assert r_op.status_code == 200
