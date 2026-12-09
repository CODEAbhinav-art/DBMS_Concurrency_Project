import os
import sys
import pytest
from decimal import Decimal
from datetime import datetime, date, timezone
import uuid

# Ensure backend root is on Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.db.models.user import User
from app.db.models.trip import Trip
from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip_seat import TripSeat
from app.db.models.reservation import Reservation
from app.db.models.user_session import UserSession
from app.services.auth_service import hash_password, hash_token

# Dedicated test engine pointing to seatlock_test
test_db_url = settings.get_test_database_url()
test_engine = create_engine(test_db_url, pool_pre_ping=True)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Ensure btree_gist extension and all tables exist on the test database before tests execute."""
    with test_engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    Base.metadata.create_all(bind=test_engine)
    yield
    # Tables can remain for inspection or be dropped if required


@pytest.fixture
def db():
    """
    Yields an isolated database session per test with clean truncation.
    """
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    yield session

    session.close()
    if transaction.is_active:
        transaction.rollback()
    connection.close()


@pytest.fixture
def client(db):
    """
    FastAPI TestClient with overridden get_db dependency.
    """
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def sample_user(db: Session) -> User:
    user = User(
        full_name="Test Passenger",
        email=f"test-{uuid.uuid4().hex[:8]}@example.com",
        phone_number="+91 99999 88888",
        password_hash=hash_password("TestPass@123"),
        role="CUSTOMER",
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def auth_headers(db: Session, sample_user: User) -> dict[str, str]:
    from datetime import timedelta
    import secrets
    raw_token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            user_id=sample_user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
    )
    db.flush()
    return {"Authorization": f"Bearer {raw_token}"}


@pytest.fixture
def operator_user(db: Session) -> User:
    user = User(
        full_name="Test Operator",
        email=f"op-{uuid.uuid4().hex[:8]}@seatlock.dev",
        phone_number="+91 90000 00001",
        password_hash=hash_password("Operator@123"),
        role="OPERATOR",
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def operator_headers(db: Session, operator_user: User) -> dict[str, str]:
    from datetime import timedelta
    import secrets
    raw_token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            user_id=operator_user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
    )
    db.flush()
    return {"Authorization": f"Bearer {raw_token}"}


@pytest.fixture
def admin_user(db: Session) -> User:
    user = User(
        full_name="Test Admin",
        email=f"admin-{uuid.uuid4().hex[:8]}@seatlock.dev",
        phone_number="+91 90000 00002",
        password_hash=hash_password("Admin@123"),
        role="ADMIN",
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def admin_headers(db: Session, admin_user: User) -> dict[str, str]:
    from datetime import timedelta
    import secrets
    raw_token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            user_id=admin_user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
    )
    db.flush()
    return {"Authorization": f"Bearer {raw_token}"}


@pytest.fixture
def sample_trip(db: Session) -> Trip:
    trip = Trip(
        train_number=f"T-{uuid.uuid4().hex[:4]}",
        train_name="Superfast Test Express",
        origin_station_code="NDLS",
        destination_station_code="MMCT",
        departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
        arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
        travel_date=date(2026, 11, 10),
        base_fare=Decimal("1100.00"),
        currency="INR",
    )
    db.add(trip)
    db.flush()
    return trip


@pytest.fixture
def sample_coach(db: Session, sample_trip: Trip) -> Coach:
    coach = Coach(
        trip_id=sample_trip.id,
        coach_code="B2",
        travel_class="2A",
        capacity=48,
        rows=8,
        columns_per_row=6,
        layout_pattern="2-aisle-2-side-2",
    )
    db.add(coach)
    db.flush()
    return coach


@pytest.fixture
def sample_seat(db: Session, sample_coach: Coach) -> Seat:
    seat = Seat(
        coach_id=sample_coach.id,
        seat_number="1E",
        row_number=1,
        column_code="E",
        berth_classification="SIDE_LOWER",
    )
    db.add(seat)
    db.flush()
    return seat


@pytest.fixture
def sample_trip_seat(db: Session, sample_trip: Trip, sample_seat: Seat) -> TripSeat:
    ts = TripSeat(
        trip_id=sample_trip.id,
        seat_id=sample_seat.id,
        status="AVAILABLE",
        fare_surcharge=Decimal("50.00"),
    )
    db.add(ts)
    db.flush()
    return ts
