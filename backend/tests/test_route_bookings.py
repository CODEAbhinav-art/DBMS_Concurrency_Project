"""
Comprehensive PostgreSQL Integration, Concurrency & Constraint Tests
for SeatLock's Route-Based Railway Reservation & Segment-Allocation Model.
"""
import concurrent.futures
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import secrets
import threading
import uuid

import psycopg.errors
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.db.models.booking import Booking, BookingPassenger, SeatAllocation
from app.db.models.coach import Coach
from app.db.models.coach_class import CoachClass
from app.db.models.seat import Seat
from app.db.models.station import Station
from app.db.models.train import Train, TrainRoute
from app.db.models.train_run import RunSeat, TrainRun, TrainRunStop
from app.db.models.user import User
from app.db.models.user_session import UserSession
from app.services.auth_service import hash_password, hash_token
from app.services.seed_railway import seed_railway_master_and_runs
from app.workers.expiry_worker import expire_batch
from tests.conftest import TestingSessionLocal


@pytest.fixture
def railway_seed(db):
    seed_railway_master_and_runs(db, run_dates=[date(2026, 11, 10), date(2026, 11, 11)])
    db.flush()
    train = db.execute(select(Train).where(Train.train_number == "12951")).scalar_one()
    route = db.execute(select(TrainRoute).where(TrainRoute.train_id == train.train_id)).scalar_one()
    run_nov10 = db.execute(
        select(TrainRun).where(TrainRun.route_id == route.route_id, TrainRun.service_date == date(2026, 11, 10))
    ).scalar_one()
    run_nov11 = db.execute(
        select(TrainRun).where(TrainRun.route_id == route.route_id, TrainRun.service_date == date(2026, 11, 11))
    ).scalar_one()
    coach_b1 = db.execute(
        select(Coach).where(Coach.train_id == train.train_id, Coach.coach_code == "B1")
    ).scalar_one()
    seat_25 = db.execute(
        select(Seat).where(Seat.coach_id == coach_b1.id, Seat.seat_number == "25")
    ).scalar_one()
    run_seat_25_nov10 = db.execute(
        select(RunSeat).where(RunSeat.train_run_id == run_nov10.train_run_id, RunSeat.seat_id == seat_25.id)
    ).scalar_one()
    run_seat_25_nov11 = db.execute(
        select(RunSeat).where(RunSeat.train_run_id == run_nov11.train_run_id, RunSeat.seat_id == seat_25.id)
    ).scalar_one()
    return {
        "train": train,
        "run_nov10": run_nov10,
        "run_nov11": run_nov11,
        "b1_25_nov10": run_seat_25_nov10,
        "b1_25_nov11": run_seat_25_nov11,
    }


def _make_user_headers(db, email_prefix: str) -> dict[str, str]:
    user = User(
        full_name=f"User {email_prefix}",
        email=f"{email_prefix}-{uuid.uuid4().hex[:8]}@example.com",
        phone_number="+91 98000 00000",
        password_hash=hash_password("TestPass@123"),
        role="CUSTOMER",
    )
    db.add(user)
    db.flush()
    raw = secrets.token_urlsafe(24)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=12),
        )
    )
    db.flush()
    return {"Authorization": f"Bearer {raw}"}


# ---------------------------------------------------------------------------
# 1. Route & Search Tests
# ---------------------------------------------------------------------------
def test_search_multiple_combinations_and_overnight_dates(client: TestClient, railway_seed):
    # Origin->Intermediate on Nov 10
    r1 = client.get("/api/v1/trains/search?from=NDLS&to=RTM&date=2026-11-10")
    assert r1.status_code == 200
    assert any(item["trainNumber"] == "12951" and item["distanceKm"] == 731 for item in r1.json())

    # Intermediate->Intermediate on Nov 10 (KOTA boards at 21:40 IST on Nov 10 -> BRC arrives Nov 11)
    r2 = client.get("/api/v1/trains/search?from=KOTA&to=BRC&date=2026-11-10")
    assert r2.status_code == 200
    t_kb = next(item for item in r2.json() if item["trainNumber"] == "12951")
    assert t_kb["distanceKm"] == 992 - 465

    # Overnight boarding check: Train 12951 started NDLS on 2026-11-10 16:55 IST,
    # reaches RTM at 01:05 IST on **2026-11-11**! Searching RTM->MMCT on 2026-11-11 MUST find that Nov 10 service run!
    r3 = client.get("/api/v1/trains/search?from=RTM&to=MMCT&date=2026-11-11")
    assert r3.status_code == 200
    matches = [item for item in r3.json() if item["trainNumber"] == "12951"]
    assert len(matches) == 1
    assert matches[0]["serviceDate"] == "2026-11-10"
    assert matches[0]["trainRunId"] == str(railway_seed["run_nov10"].train_run_id)

    # Reverse direction (MMCT -> NDLS) returns empty
    r_rev = client.get("/api/v1/trains/search?from=MMCT&to=NDLS&date=2026-11-10")
    assert r_rev.status_code == 200
    assert r_rev.json() == []

    # Identical source & destination rejected cleanly
    r_same = client.get("/api/v1/trains/search?from=NDLS&to=NDLS&date=2026-11-10")
    assert r_same.status_code == 400

    # Route inspection endpoint
    run_id = railway_seed["run_nov10"].train_run_id
    r_route = client.get(f"/api/v1/train-runs/{run_id}/route?from=KOTA&to=BRC")
    assert r_route.status_code == 200
    stops = r_route.json()["stops"]
    assert [s["stationCode"] for s in stops] == ["NDLS", "KOTA", "RTM", "BRC", "ST", "MMCT"]
    assert stops[1]["isBoardingStop"] is True and stops[3]["isAlightingStop"] is True


# ---------------------------------------------------------------------------
# 2. Core Segment Allocation & Demo Scenario (B1-25)
# ---------------------------------------------------------------------------
def test_canonical_segment_reuse_and_overlap_rejection_b1_25(client: TestClient, db, railway_seed):
    run_id = str(railway_seed["run_nov10"].train_run_id)
    b1_25_id = str(railway_seed["b1_25_nov10"].run_seat_id)
    h1 = _make_user_headers(db, "pax-a")
    h2 = _make_user_headers(db, "pax-b")
    h3 = _make_user_headers(db, "pax-c")

    # 1. Passenger A books B1-25 from NDLS (1) -> RTM (3)
    res_a = client.post(
        "/api/v1/bookings",
        headers=h1,
        json={
            "trainRunId": run_id,
            "fromStationCode": "NDLS",
            "toStationCode": "RTM",
            "classCode": "2A",
            "passengers": [{"fullName": "Passenger A", "age": 30, "gender": "MALE"}],
            "preferredRunSeatIds": [b1_25_id],
        },
    )
    assert res_a.status_code == 201, res_a.text
    pnr_a = res_a.json()["pnr"]
    assert client.post(f"/api/v1/bookings/{pnr_a}/confirm", headers=h1, json={"paymentMethod": "UPI"}).status_code == 200

    # Check availability for RTM -> MMCT: B1-25 MUST still be AVAILABLE (with occupiedSegments showing NDLS->RTM)
    avail_rtm = client.get(f"/api/v1/train-runs/{run_id}/availability?from=RTM&to=MMCT&travelClass=2A")
    assert avail_rtm.status_code == 200
    b1_coach = next(c for c in avail_rtm.json()["coaches"] if c["coachCode"] == "B1")
    seat25_rtm = next(s for s in b1_coach["seats"] if s["runSeatId"] == b1_25_id)
    assert seat25_rtm["segmentStatus"] == "AVAILABLE"
    assert len(seat25_rtm["occupiedSegments"]) == 1

    # 2. Passenger B books the SAME physical seat B1-25 from RTM (3) -> MMCT (6)
    res_b = client.post(
        "/api/v1/bookings",
        headers=h2,
        json={
            "trainRunId": run_id,
            "fromStationCode": "RTM",
            "toStationCode": "MMCT",
            "classCode": "2A",
            "passengers": [{"fullName": "Passenger B", "age": 26, "gender": "FEMALE"}],
            "preferredRunSeatIds": [b1_25_id],
        },
    )
    assert res_b.status_code == 201, res_b.text
    pnr_b = res_b.json()["pnr"]
    assert client.post(f"/api/v1/bookings/{pnr_b}/confirm", headers=h2, json={"paymentMethod": "UPI"}).status_code == 200

    # 3. Passenger C attempts overlapping segment KOTA (2) -> BRC (4) on B1-25 -> MUST be rejected (409)!
    res_c = client.post(
        "/api/v1/bookings",
        headers=h3,
        json={
            "trainRunId": run_id,
            "fromStationCode": "KOTA",
            "toStationCode": "BRC",
            "classCode": "2A",
            "passengers": [{"fullName": "Passenger C", "age": 34, "gender": "MALE"}],
            "preferredRunSeatIds": [b1_25_id],
        },
    )
    assert res_c.status_code == 409
    assert res_c.json()["detail"]["code"] == "SEAT_SEGMENT_CONFLICT"

    # 4. Different dated train run (2026-11-11) has completely independent inventory for KOTA -> BRC on B1-25
    res_next_day = client.post(
        "/api/v1/bookings",
        headers=h3,
        json={
            "trainRunId": str(railway_seed["run_nov11"].train_run_id),
            "fromStationCode": "KOTA",
            "toStationCode": "BRC",
            "classCode": "2A",
            "passengers": [{"fullName": "Passenger C", "age": 34, "gender": "MALE"}],
            "preferredRunSeatIds": [str(railway_seed["b1_25_nov11"].run_seat_id)],
        },
    )
    assert res_next_day.status_code == 201


# ---------------------------------------------------------------------------
# 3. Lifecycle: Failed Payment, Expiry, Late Payment, Cancellation, Idempotency
# ---------------------------------------------------------------------------
def test_booking_lifecycle_payment_expiry_cancel_and_idempotency(client: TestClient, db, railway_seed):
    run_id = str(railway_seed["run_nov10"].train_run_id)
    b1_25_id = str(railway_seed["b1_25_nov10"].run_seat_id)
    headers = _make_user_headers(db, "lifecycle")
    other_headers = _make_user_headers(db, "other-user")

    payload = {
        "trainRunId": run_id,
        "fromStationCode": "NDLS",
        "toStationCode": "BRC",
        "classCode": "2A",
        "passengers": [{"fullName": "Test One", "age": 29, "gender": "MALE", "berthPreference": "LOWER"}],
        "preferredRunSeatIds": [b1_25_id],
    }

    # Idempotency create + replay
    r1 = client.post("/api/v1/bookings", headers={**headers, "Idempotency-Key": "bk-idem-1"}, json=payload)
    assert r1.status_code == 201
    pnr = r1.json()["pnr"]

    r_replay = client.post("/api/v1/bookings", headers={**headers, "Idempotency-Key": "bk-idem-1"}, json=payload)
    assert r_replay.status_code == 200
    assert r_replay.json()["pnr"] == pnr

    # Same key + different payload -> 422
    bad_payload = {**payload, "toStationCode": "MMCT"}
    r_mismatch = client.post("/api/v1/bookings", headers={**headers, "Idempotency-Key": "bk-idem-1"}, json=bad_payload)
    assert r_mismatch.status_code == 422

    # Simulated payment FAILURE -> 402 and hold stays HELD
    r_fail = client.post(
        f"/api/v1/bookings/{pnr}/confirm",
        headers=headers,
        json={"paymentMethod": "UPI", "simulatedOutcome": "FAILURE"},
    )
    assert r_fail.status_code == 402
    assert client.get(f"/api/v1/bookings/{pnr}", headers=headers).json()["bookingStatus"] == "HELD"

    # Cross-user access forbidden
    assert client.get(f"/api/v1/bookings/{pnr}", headers=other_headers).status_code == 403

    # Confirm succeeds
    r_ok = client.post(
        f"/api/v1/bookings/{pnr}/confirm",
        headers=headers,
        json={"paymentMethod": "UPI", "simulatedOutcome": "SUCCESS"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["bookingStatus"] == "CONFIRMED"
    assert len(r_ok.json()["paymentAttempts"]) == 2

    # Cancel releases segment cleanly while retaining history
    r_cancel = client.post(f"/api/v1/bookings/{pnr}/cancel", headers=headers)
    assert r_cancel.status_code == 200
    assert r_cancel.json()["releasedAllocations"] == 1
    bk_after = client.get(f"/api/v1/bookings/{pnr}", headers=headers).json()
    assert bk_after["bookingStatus"] == "CANCELLED"
    assert bk_after["passengers"][0]["allocationStatus"] == "CANCELLED"

    # Now another user can book B1-25 on the freed segment!
    r_rebook = client.post("/api/v1/bookings", headers=other_headers, json=payload)
    assert r_rebook.status_code == 201
    pnr_expired = r_rebook.json()["pnr"]

    # Force overdue hold expiry -> late payment must return 410 and NEVER resurrect
    bk_row = db.execute(select(Booking).where(Booking.pnr == pnr_expired)).scalar_one()
    past = datetime.now(timezone.utc) - timedelta(minutes=2)
    bk_row.hold_expires_at = past
    for a in db.execute(select(SeatAllocation).where(SeatAllocation.booking_id == bk_row.booking_id)).scalars().all():
        a.expires_at = past
    db.flush()

    r_late = client.post(
        f"/api/v1/bookings/{pnr_expired}/confirm",
        headers=other_headers,
        json={"paymentMethod": "UPI", "simulatedOutcome": "SUCCESS"},
    )
    assert r_late.status_code == 410
    assert client.get(f"/api/v1/bookings/{pnr_expired}", headers=other_headers).json()["bookingStatus"] == "EXPIRED"


# ---------------------------------------------------------------------------
# 4. PostgreSQL Engine Constraints (GiST Exclusion, Composite FKs, CHECKs)
# ---------------------------------------------------------------------------
def test_postgres_exclusion_and_composite_fk_constraints(db, railway_seed):
    run_id = railway_seed["run_nov10"].train_run_id
    run_seat_id = railway_seed["b1_25_nov10"].run_seat_id
    class_2a = db.execute(select(CoachClass).where(CoachClass.class_code == "2A")).scalar_one()
    user = User(
        full_name="Constraint Test",
        email=f"con-{uuid.uuid4().hex[:6]}@example.com",
        password_hash=hash_password("Pass@123"),
    )
    db.add(user)
    db.flush()

    # Create Booking 1 on [1, 4)
    b1 = Booking(
        pnr=f"PNR-C1-{uuid.uuid4().hex[:6]}",
        user_id=user.id,
        train_run_id=run_id,
        class_id=class_2a.class_id,
        from_stop_sequence=1,
        to_stop_sequence=4,
        booking_status="HELD",
        hold_expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        distance_km=992,
        base_fare=Decimal("320.00"),
        distance_charge=Decimal("1835.20"),
        reservation_charge=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        per_passenger_fare=Decimal("2305.20"),
        passenger_count=1,
        total_amount=Decimal("2305.20"),
    )
    db.add(b1)
    db.flush()
    p1 = BookingPassenger(booking_id=b1.booking_id, passenger_number=1, passenger_name="P1", age=25, gender="MALE")
    db.add(p1)
    db.flush()
    db.add(
        SeatAllocation(
            booking_id=b1.booking_id,
            passenger_id=p1.passenger_id,
            train_run_id=run_id,
            run_seat_id=run_seat_id,
            from_stop_sequence=1,
            to_stop_sequence=4,
            status="HELD",
            expires_at=b1.hold_expires_at,
        )
    )
    db.flush()

    # Booking 2 on overlapping [2, 5) directly hitting PostgreSQL excl_seat_allocation_no_overlap
    b2 = Booking(
        pnr=f"PNR-C2-{uuid.uuid4().hex[:6]}",
        user_id=user.id,
        train_run_id=run_id,
        class_id=class_2a.class_id,
        from_stop_sequence=2,
        to_stop_sequence=5,
        booking_status="CONFIRMED",
        distance_km=656,
        base_fare=Decimal("320.00"),
        distance_charge=Decimal("1213.60"),
        reservation_charge=Decimal("50.00"),
        service_charge=Decimal("100.00"),
        per_passenger_fare=Decimal("1683.60"),
        passenger_count=1,
        total_amount=Decimal("1683.60"),
    )
    db.add(b2)
    db.flush()
    p2 = BookingPassenger(booking_id=b2.booking_id, passenger_number=1, passenger_name="P2", age=26, gender="FEMALE")
    db.add(p2)
    db.flush()

    with pytest.raises(IntegrityError) as exc_info:
        with db.begin_nested():
            db.add(
                SeatAllocation(
                    booking_id=b2.booking_id,
                    passenger_id=p2.passenger_id,
                    train_run_id=run_id,
                    run_seat_id=run_seat_id,
                    from_stop_sequence=2,
                    to_stop_sequence=5,
                    status="CONFIRMED",
                )
            )
            db.flush()
    assert isinstance(exc_info.value.orig, psycopg.errors.ExclusionViolation)

    # Composite FK check: mismatching passenger_id from b1 onto b2 must fail fk_alloc_passenger_booking
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.add(
                SeatAllocation(
                    booking_id=b2.booking_id,
                    passenger_id=p1.passenger_id,
                    train_run_id=run_id,
                    run_seat_id=run_seat_id,
                    from_stop_sequence=2,
                    to_stop_sequence=5,
                    status="CANCELLED",
                )
            )
            db.flush()


# ---------------------------------------------------------------------------
# 5. Multi-Threaded PostgreSQL Concurrency & Multi-Passenger Atomicity
# ---------------------------------------------------------------------------
def _setup_committed_scratch_run(seat_count: int = 1):
    train_id = uuid.uuid4()
    route_id = uuid.uuid4()
    run_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    run_seat_ids: list[uuid.UUID] = []

    with TestingSessionLocal() as s:
        cc = s.execute(select(CoachClass).where(CoachClass.class_code == "2A")).scalar_one_or_none()
        if not cc:
            cc = CoachClass(class_code="2A", class_name="AC 2 Tier", sort_order=2)
            s.add(cc)
            s.flush()
        from app.db.models.coach_class import FareRule
        fr = s.execute(select(FareRule).where(FareRule.class_id == cc.class_id)).scalar_one_or_none()
        if not fr:
            s.add(
                FareRule(
                    class_id=cc.class_id,
                    base_fare=Decimal("320.00"),
                    fare_per_km=Decimal("1.8500"),
                    reservation_charge=Decimal("50.00"),
                    service_charge=Decimal("100.00"),
                    effective_from=date(2026, 1, 1),
                )
            )
            s.flush()
        stations = s.execute(select(Station).limit(5)).scalars().all()
        if len(stations) < 5:
            for i in range(5 - len(stations)):
                st = Station(
                    station_code=f"TS{i}{train_id.hex[:3]}".upper(),
                    station_name=f"Test Stn {i}",
                    city="TestCity",
                    state="TestState",
                )
                s.add(st)
                s.flush()
                stations.append(st)

        s.add(Train(train_id=train_id, train_number=f"TR-{train_id.hex[:6]}", train_name="Test Race", train_type="TEST"))
        s.flush()
        s.add(TrainRoute(route_id=route_id, train_id=train_id, route_code=f"RT-{train_id.hex[:6]}", effective_from=date(2026, 1, 1)))
        s.flush()
        s.add(
            Coach(
                id=coach_id,
                trip_id=None,
                train_id=train_id,
                class_id=cc.class_id,
                coach_position=1,
                coach_code="B1",
                travel_class=cc.class_code,
                capacity=seat_count,
                rows=seat_count,
                columns_per_row=1,
            )
        )
        s.flush()
        s.add(TrainRun(train_run_id=run_id, route_id=route_id, service_date=date(2031, 5, 1), status="SCHEDULED"))
        s.flush()
        base_dt = datetime(2031, 5, 1, 9, 0, tzinfo=timezone.utc)
        for seq in range(1, 6):
            s.add(
                TrainRunStop(
                    train_run_id=run_id,
                    station_id=stations[seq - 1].station_id,
                    stop_sequence=seq,
                    arrival_at=base_dt + timedelta(hours=seq) if seq > 1 else None,
                    departure_at=base_dt + timedelta(hours=seq, minutes=5) if seq < 5 else None,
                    distance_from_origin=(seq - 1) * 200,
                )
            )
        for idx in range(seat_count):
            seat = Seat(
                coach_id=coach_id,
                seat_number=str(idx + 1),
                row_number=idx + 1,
                column_code="A",
                berth_classification="WINDOW",
                berth_type="LOWER",
                position="WINDOW",
            )
            s.add(seat)
            s.flush()
            rs = RunSeat(train_run_id=run_id, seat_id=seat.id, is_enabled=True)
            s.add(rs)
            s.flush()
            run_seat_ids.append(rs.run_seat_id)
        station_codes = [st.station_code for st in stations[:5]]
        s.commit()

    return {
        "train_id": train_id,
        "route_id": route_id,
        "run_id": run_id,
        "coach_id": coach_id,
        "run_seat_ids": run_seat_ids,
        "station_codes": station_codes,
    }


def _cleanup_scratch_run(meta):
    run_id = meta["run_id"]
    with TestingSessionLocal() as s:
        s.execute(text("DELETE FROM seat_allocations WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM bookings WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM run_seats WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM train_run_stops WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM train_runs WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM seats WHERE coach_id = :c"), {"c": meta["coach_id"]})
        s.execute(text("DELETE FROM coaches WHERE id = :c"), {"c": meta["coach_id"]})
        s.execute(text("DELETE FROM train_routes WHERE route_id = :rt"), {"rt": meta["route_id"]})
        s.execute(text("DELETE FROM trains WHERE train_id = :t"), {"t": meta["train_id"]})
        s.commit()


def test_concurrent_overlapping_vs_adjacent_segment_races():
    meta = _setup_committed_scratch_run(seat_count=1)
    try:
        from app.schemas.railway import CreateBookingRequest, PassengerInput
        from app.services.railway_booking_service import create_booking

        # Race 1: 12 threads racing for overlapping [1,4), [2,5), [1,3) on 1 seat -> EXACTLY 1 winner
        n_workers = 12
        barrier = threading.Barrier(n_workers, timeout=15)
        codes = meta["station_codes"]
        overlap_pairs = [(codes[0], codes[3]), (codes[1], codes[4]), (codes[0], codes[2])]

        def _worker_overlap(idx: int):
            f_c, t_c = overlap_pairs[idx % 3]
            with TestingSessionLocal() as s:
                user = User(
                    full_name=f"Race {idx}",
                    email=f"race-{uuid.uuid4().hex[:8]}@example.com",
                    password_hash="x",
                )
                s.add(user)
                s.commit()
                barrier.wait()
                try:
                    bk, _ = create_booking(
                        s,
                        payload=CreateBookingRequest(
                            trainRunId=meta["run_id"],
                            fromStationCode=f_c,
                            toStationCode=t_c,
                            classCode="2A",
                            passengers=[PassengerInput(fullName=f"Race {idx}", age=25, gender="MALE")],
                            preferredRunSeatIds=[meta["run_seat_ids"][0]],
                        ),
                        current_user=user,
                    )
                    return ("WIN", bk.pnr)
                except Exception:
                    return ("CONFLICT", None)

        with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as pool:
            outcomes = list(pool.map(_worker_overlap, range(n_workers)))
        assert sum(1 for o, _ in outcomes if o == "WIN") == 1

        # Clean allocations on scratch run before Race 2
        with TestingSessionLocal() as s:
            s.execute(text("DELETE FROM seat_allocations WHERE train_run_id = :r"), {"r": meta["run_id"]})
            s.execute(text("DELETE FROM bookings WHERE train_run_id = :r"), {"r": meta["run_id"]})
            s.commit()

        # Race 2: 9 threads racing across 3 DISJOINT adjacent intervals [1,2), [2,4), [4,5) on 1 seat -> 3 winners!
        barrier2 = threading.Barrier(9, timeout=15)
        disjoint_pairs = [(codes[0], codes[1]), (codes[1], codes[3]), (codes[3], codes[4])]

        def _worker_disjoint(idx: int):
            f_c, t_c = disjoint_pairs[idx % 3]
            with TestingSessionLocal() as s:
                user = User(
                    full_name=f"Adj {idx}",
                    email=f"adj-{uuid.uuid4().hex[:8]}@example.com",
                    password_hash="x",
                )
                s.add(user)
                s.commit()
                barrier2.wait()
                try:
                    bk, _ = create_booking(
                        s,
                        payload=CreateBookingRequest(
                            trainRunId=meta["run_id"],
                            fromStationCode=f_c,
                            toStationCode=t_c,
                            classCode="2A",
                            passengers=[PassengerInput(fullName=f"Adj {idx}", age=25, gender="FEMALE")],
                            preferredRunSeatIds=[meta["run_seat_ids"][0]],
                        ),
                        current_user=user,
                    )
                    return ("WIN", f_c, t_c, bk.pnr)
                except Exception:
                    return ("CONFLICT", f_c, t_c, None)

        with concurrent.futures.ThreadPoolExecutor(max_workers=9) as pool:
            adj_outcomes = list(pool.map(_worker_disjoint, range(9)))
        winners = [o for o in adj_outcomes if o[0] == "WIN"]
        assert len(winners) == 3
        assert {(w[1], w[2]) for w in winners} == set(disjoint_pairs)
    finally:
        _cleanup_scratch_run(meta)


def test_multi_passenger_all_or_nothing_rollback_and_expiry_worker():
    meta = _setup_committed_scratch_run(seat_count=2)
    try:
        from app.schemas.railway import CreateBookingRequest, PassengerInput
        from app.services.railway_booking_service import create_booking

        codes = meta["station_codes"]
        with TestingSessionLocal() as s:
            u = User(full_name="Group", email=f"grp-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
            s.add(u)
            s.commit()

            # Request 3 passengers when only 2 seats exist -> MUST fail 409 with ZERO partial allocations
            with pytest.raises(Exception):
                create_booking(
                    s,
                    payload=CreateBookingRequest(
                        trainRunId=meta["run_id"],
                        fromStationCode=codes[0],
                        toStationCode=codes[3],
                        classCode="2A",
                        passengers=[
                            PassengerInput(fullName="P1", age=25, gender="MALE"),
                            PassengerInput(fullName="P2", age=26, gender="FEMALE"),
                            PassengerInput(fullName="P3", age=27, gender="MALE"),
                        ],
                    ),
                    current_user=u,
                )

            assert s.execute(
                select(Booking).where(Booking.train_run_id == meta["run_id"])
            ).scalars().all() == []
            assert s.execute(
                select(SeatAllocation).where(SeatAllocation.train_run_id == meta["run_id"])
            ).scalars().all() == []

            # Book 2 passengers successfully, then force expiry and verify repeated expiry_worker safety
            bk, _ = create_booking(
                s,
                payload=CreateBookingRequest(
                    trainRunId=meta["run_id"],
                    fromStationCode=codes[0],
                    toStationCode=codes[3],
                    classCode="2A",
                    passengers=[
                        PassengerInput(fullName="P1", age=25, gender="MALE"),
                        PassengerInput(fullName="P2", age=26, gender="FEMALE"),
                    ],
                ),
                current_user=u,
            )
            past = datetime.now(timezone.utc) - timedelta(minutes=5)
            bk_db = s.execute(select(Booking).where(Booking.pnr == bk.pnr)).scalar_one()
            bk_db.hold_expires_at = past
            s.commit()

        assert expire_batch(session_factory=TestingSessionLocal, limit=50) >= 1
        assert expire_batch(session_factory=TestingSessionLocal, limit=50) == 0
        with TestingSessionLocal() as s:
            bk_db = s.execute(select(Booking).where(Booking.pnr == bk.pnr)).scalar_one()
            assert bk_db.booking_status == "EXPIRED"
            allocs = s.execute(select(SeatAllocation).where(SeatAllocation.booking_id == bk_db.booking_id)).scalars().all()
            assert all(a.status == "EXPIRED" for a in allocs)
    finally:
        _cleanup_scratch_run(meta)
