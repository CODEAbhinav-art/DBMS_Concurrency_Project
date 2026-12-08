# SeatLock Backend — High-Concurrency Reservation Platform

SeatLock backend is a transactional database systems project engineered for strict concurrency safety, mathematical fare consistency, zero overbooking, and provable data integrity.

---

## 1. Technology Stack

- **Runtime:** Python 3.13+
- **Framework:** FastAPI
- **Database:** PostgreSQL 17
- **ORM & Connection Pooling:** SQLAlchemy 2.x
- **Schema Migrations:** Alembic
- **Driver:** Psycopg 3 (`psycopg[binary]`)
- **Data Validation & Settings:** Pydantic v2
- **Testing:** Pytest & HTTPX

---

## 2. Directory Layout

```
backend/
├── app/
│   ├── main.py                  # FastAPI application factory & CORS configuration
│   ├── core/
│   │   ├── config.py            # Pydantic BaseSettings environment loader
│   │   └── logging.py           # Structured logging configuration
│   ├── db/
│   │   ├── base.py              # DeclarativeBase foundation
│   │   ├── session.py           # Synchronous SQLAlchemy 2.x sessionmaker
│   │   └── models/              # Normalized relational models
│   │       ├── user.py          # Users & accounts
│   │       ├── trip.py          # Scheduled railway services & routes
│   │       ├── coach.py         # Physical carriages (B1, B2, A1)
│   │       ├── seat.py          # Master seat catalogue per carriage
│   │       ├── trip_seat.py     # Authoritative inventory availability & locks
│   │       ├── reservation.py   # Booking lifecycle & Invariant A partial index
│   │       ├── idempotency.py   # Request deduplication & network retry safety
│   │       └── outbox.py        # Transactional outbox event publishing
│   ├── schemas/
│   │   ├── health.py            # Health check schemas
│   │   ├── trips.py             # Station, trip, coach & seat layout schemas
│   │   ├── reservations.py      # Hold, confirmation & pricing schemas
│   │   └── common.py            # Standardized error response contracts
│   ├── api/
│   │   └── v1/
│   │       ├── router.py        # Centralized v1 router
│   │       └── endpoints/
│   │           ├── health.py    # GET /api/v1/health live probe
│   │           ├── trips.py     # Trip search, coach manifest, seat inventory
│   │           └── reservations.py # Hold, confirm, cancel, query reservation lifecycle
│   └── services/                # Concurrency-safe business logic & locking
│       ├── pricing.py           # Single source of truth Decimal pricing engine
│       ├── idempotency.py       # Canonical SHA-256 request hashing & replay
│       ├── trips_service.py     # High-throughput trip queries & IST formatting
│       └── reservation_service.py # Row-locking, lazy expiration, atomic commit
├── alembic/
│   ├── env.py                   # Dynamic configuration & metadata binding
│   └── versions/                # Versioned migration scripts (inc. composite FK)
├── scripts/
│   ├── seed.py                  # Idempotent, deterministic 240-seat database seeder
│   └── test_live_flow.py        # Automated live E2E lifecycle test runner
├── tests/
│   ├── conftest.py              # Pytest fixtures & isolated test database setup
│   ├── test_health.py           # Health endpoint tests
│   ├── test_models.py           # Model integrity, FKs & Check constraints
│   ├── test_partial_unique_index.py # Concurrency Invariant A verification
│   ├── test_api_trips.py        # Trip search, coach, and seat layout tests
│   ├── test_api_reservations.py # Lifecycle, lazy expiry, cancellation, idempotency
│   └── test_concurrency.py      # 50-thread concurrent stress test on single seat
├── requirements.txt
├── alembic.ini
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

---

## 3. Local Development Setup

### 3.1 Prerequisites
- Python 3.13+
- PostgreSQL 17 (local service or Docker)

### 3.2 Environment Configuration
Copy the template environment file:
```bash
cp .env.example .env
```
Ensure `DATABASE_URL` and `TEST_DATABASE_URL` reflect your PostgreSQL credentials. By default, SeatLock connects to:
- Development: `postgresql+psycopg://postgres:postgres@localhost:5433/seatlock_dev`
- Test: `postgresql+psycopg://postgres:postgres@localhost:5433/seatlock_test`

### 3.3 Virtual Environment & Dependencies
```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
```

### 3.4 Migrations & Database Seeding
Apply Alembic migrations to head:
```bash
alembic upgrade head
```
Seed deterministic sample data (Train 12951, Coach B2, users, seats, and inventory states):
```bash
python scripts/seed.py
```

### 3.5 Starting the Application
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Interactive API documentation will be available at:
- Swagger UI: `http://localhost:8000/api/v1/docs`
- ReDoc: `http://localhost:8000/api/v1/redoc`
- Health Probe: `http://localhost:8000/api/v1/health`

---

## 4. Running the Test Suite

The test suite runs against a separate test database (`seatlock_test`), guaranteeing no test mutations pollute your development environment:
```bash
pytest -v
```
All **27 tests** run in ~2.5 seconds and verify:
- Live database connectivity and health probe.
- Check constraints (valid berth classifications, inventory statuses, positive capacities).
- Foreign key cascading and deletion restrictions (`fk_reservations_trip_seat_inventory`).
- Unique constraints on coaches, seats, and inventory.
- **Invariant A**: PostgreSQL partial unique index enforcement (`uq_active_trip_seat`) rejecting concurrent holds on the same seat.
- Station search filtering with exact codes (`NDLS`, `MMCT`) and city-wide metro groups (`ALL_DEL`, `ALL_BOM`).
- Reservation hold lifecycle, server-side pricing consistency, and atomic confirmation.
- 10-minute hold window with lazy expiration releasing abandoned seats back to `AVAILABLE`.
- Scoped idempotency with duplicate replay and payload mismatch rejection (HTTP 422).
- Cancellation of active holds with inventory release, and rejection of confirmed ticket cancellations.
- **High-Concurrency Stress Testing (`test_concurrency.py`)**: 50 independent threads attempting to hold the exact same seat simultaneously. Asserts exactly 1 winner (HTTP 201) and exactly 49 conflicts (HTTP 409).

---

## 5. Docker Deployment

To launch PostgreSQL and the backend via Docker Compose:
```bash
docker compose up --build
```
PostgreSQL will expose port `5433` and the backend will expose port `8000`.
