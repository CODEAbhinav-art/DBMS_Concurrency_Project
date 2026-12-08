# SeatLock — Complete Project Context & Engineering Handoff

**Document Purpose:** Complete technical handoff and current-state audit for continuing development of **SeatLock** (including switching coding agent to OpenAI Codex).  
**Last Verified Against Repository:** `D:\DBMS_Project\` on `2026-12-08`  
**Important Verification Note:** All file paths, symbol names, dependency versions, schema definitions, and code-level findings in this document were inspected directly from repository files. Live database row counts in `seatlock_dev` were **not** queried during this handoff because PostgreSQL was not running and existing services were not started/stopped.

---

## 1. Project Background

### 1.1 What SeatLock Is
SeatLock is a concurrency-safe railway reservation and seat allocation system built with **React + TypeScript**, **FastAPI**, **SQLAlchemy 2.x**, and **PostgreSQL 17**. It models Indian Railways-style coach seat selection (`1A` and `2A` berth layouts), 10-minute temporary seat holds, atomic booking confirmation, hold cancellation, and conflict rejection under concurrent demand.

### 1.2 Original Problem Statement
Conventional CRUD booking prototypes check seat availability with a `SELECT`, decide in application memory that a seat is free, and then `INSERT` a reservation. Under concurrent requests for the same seat, multiple transactions observe the seat as available before either commits, causing **double-bookings (lost updates / write skew)**.

SeatLock addresses this by combining:
1. Pessimistic row-level locking (`SELECT ... FOR UPDATE`) on physical seat inventory (`trip_seats`).
2. A PostgreSQL **partial unique index** (`uq_active_trip_seat`) preventing more than one active (`HELD` or `CONFIRMED`) reservation for the same `(trip_id, seat_id)`.
3. A **composite foreign key** (`fk_reservations_trip_seat_inventory`) binding every reservation to a real `(trip_id, seat_id)` inventory record.
4. Scoped idempotency (`idempotency_records`) and a transactional outbox (`outbox_events`).

### 1.3 Why This Project Was Selected & Primary Objectives
SeatLock was selected as an academic **Database Management Systems (DBMS)** project to move beyond basic CRUD forms and demonstrate how relational database engines enforce correctness under concurrency.

Primary objectives:
- Enforce **zero double-bookings** at the PostgreSQL storage/index level, not merely in Python/JavaScript application checks.
- Preserve **full audit history** (`EXPIRED`, `CANCELLED` rows remain in `reservations` while allowing future bookings of the same seat).
- Keep **physical inventory state** (`trip_seats.status`) strictly separated from **customer booking lifecycle state** (`reservations.status`).
- Calculate itemized fares authoritatively on the server using fixed-precision `NUMERIC(10, 2)` / `Decimal`.
- Expose an interactive booking UI backed by live PostgreSQL queries.

### 1.4 Database Concepts Demonstrated
- Relational schema design and 1NF / 2NF / 3NF normalization.
- Surrogate UUID primary keys, foreign key actions (`CASCADE` for schedule hierarchy, `RESTRICT` for financial/audit integrity), and composite foreign keys.
- Domain enforcement via `CHECK` constraints and composite `UNIQUE` constraints.
- Composite query indexes and PostgreSQL **partial unique indexes** (`WHERE status IN ('HELD', 'CONFIRMED')`).
- ACID transaction boundaries, pessimistic row locks (`FOR UPDATE`), and canonical lock ordering to prevent deadlocks.
- Optimistic version counter column (`trip_seats.version`) and timestamp-driven lazy expiration.
- Idempotency deduplication and Transactional Outbox pattern.

### 1.5 Academic DBMS Objectives vs. Additional Engineering Features

| Category | Scope | Examples in SeatLock |
| :--- | :--- | :--- |
| **Core Academic DBMS Objectives** (Governing Scope for Submission) | Relational modeling, ER design, 1NF–3NF normalization, DDL/DML SQL scripts, constraints, joins/aggregations/subqueries, ACID transactions, row locks, partial unique index concurrency proof. | 8-table PostgreSQL schema, `fk_reservations_trip_seat_inventory`, `uq_active_trip_seat`, `SELECT ... FOR UPDATE`, 50-thread contention test (`tests/test_concurrency.py`), working booking flow. |
| **Additional Engineering Features** (Built / Planned Beyond Minimum Academic Scope) | Production-style SaaS frontend polish, multi-tab dashboards, concurrency simulator UI, background outbox worker, retry/idempotency headers. | `outbox_events` publisher (table + writes exist; worker not built), `idempotency_records`, React Query UI, planned tabs (`My reservations`, `Operations`, `Concurrency lab` — currently placeholders). |

---

## 2. Complete Implementation History

| Stage | What Was Implemented | Key Decisions & Rationale | What Remains Unfinished |
| :--- | :--- | :--- | :--- |
| **1. Initial PRD & Design System** | Defined SeatLock product identity and design system in `.agents/skills/seatlock-product-design/` (`SKILL.md`, `design-tokens.md`, `component-guidelines.md`, `interaction-patterns.md`, `preview-booking.html`). | Enforced a strict light theme (`#F8FAFC` background, `#FFFFFF` cards, `#356AE6` primary accent, `#0D9488` confirmation accent) and monospace identifiers (`IBM Plex Mono`). | No standalone PRD markdown file exists in `docs/`; design governance lives in `.agents/skills/seatlock-product-design/`. |
| **2. Frontend Scaffolding & Mock Booking UI** | Built `frontend/` with React 19, Vite 8, TypeScript, CSS design tokens, TanStack Query, `AppShell`, `TopNav`, `BookingPage`, `TripSearchForm`, `TripCard`, `CoachSelector`, 48-seat/24-seat `SeatGrid`, `BookingSummaryPanel`, `HoldCountdown`, `BookingConfirmation`, and mock fixtures (`src/mocks/`). | Avoided Zustand, Recharts, and WebSockets per stack constraints. Separated `SeatInventoryStatus` (`AVAILABLE`, `HELD`, `BOOKED`, `DISABLED`) from `ReservationStatus` (`HELD`, `CONFIRMED`, `EXPIRED`, `CANCELLED`). Added `frontend/docs/api-contracts.md`. | Only the `Book a seat` tab is implemented; `My reservations`, `Operations`, and `Concurrency lab` render `EmptyState` placeholders in `frontend/src/App.tsx`. |
| **3. Frontend Data-Consistency & Regression Audit** | Centralized fare logic in `frontend/src/lib/pricing.ts` and berth labels/surcharges in `frontend/src/lib/seatClassification.ts`; fixed `1E` berth mismatch (`SIDE_LOWER`) and fare mismatches (`₹1,300` for `1E`, `₹1,250` for `1B`); verified with `frontend/test-e2e.mjs`. | Eliminated hardcoded split pricing and contradicting seat descriptions across `TripCard`, `BookingSummaryPanel`, and `BookingConfirmation`. | `BookingPage.tsx` still hardcodes passenger `"Arjun Mehta"` (`arjun@example.com`); `DemoBanner` and `BookingConfirmation` still display static demo copy even when live mode is enabled. |
| **4. Backend Stage 1: DB Architecture & Foundation** | Created `backend/` FastAPI app, SQLAlchemy 2.x synchronous engine (`app/db/session.py`), 8 ORM models (`app/db/models/`), initial Alembic migration `e8e26850d005_initial_schema.py`, deterministic seeder `scripts/seed.py`, `GET /api/v1/health`, and 14 initial model/index/health tests. Created `docs/database-design.md`, `docs/database-invariants.md`, `docs/api-contracts.md`. | Chose PostgreSQL 17, synchronous SQLAlchemy 2.x + `psycopg` v3, and Alembic for clear transaction boundaries without async ORM complexity. Installed local PostgreSQL 17 (`backend/.pgdata` on port `5433`) because Docker Desktop was unavailable. | None for Stage 1 foundation; Docker setup exists (`Dockerfile`, `docker-compose.yml`) but local development uses native PostgreSQL 17. |
| **5. Backend Stage 2: Audit, Migration & Reservation Engine** | Added Alembic migration `3d738e3df671_add_composite_fk_reservation_trip_seat.py` (`fk_reservations_trip_seat_inventory`). Extended `scripts/seed.py` to seed Trains `12951` and `12953` (240 seats across 6 coaches). Implemented `trips_service.py`, `pricing.py`, `idempotency.py`, `reservation_service.py`, and endpoints under `/api/v1/trips` and `/api/v1/reservations`. | Enforced canonical row-lock order (`trip_seats` first via `FOR UPDATE`, then `reservations`), lazy hold expiration on hold/confirm, server-side `Decimal` pricing, SHA-256 idempotency checks, and transactional `OutboxEvent` inserts. | **Outbox relay worker:** `outbox_events` rows are inserted atomically, but no consumer/dispatcher processes `PENDING` events yet. **Lazy expiration on reads:** `GET /trips/{id}/seats` and `GET /trips/{id}/coaches` do *not* expire stale `HELD` seats on read (only `create_reservation_hold` and `confirm_reservation` do). |
| **6. Concurrency & Integration Verification** | Added `tests/test_api_trips.py`, `tests/test_api_reservations.py`, and `tests/test_concurrency.py` (27 total backend tests previously reported passing; `scripts/test_live_flow.py` created for HTTP verification through Vite proxy). Configured `frontend/.env` (`VITE_USE_MOCK_DATA=false`) and `frontend/vite.config.ts` `/api` proxy to `http://127.0.0.1:8000`. | Tested 50 simultaneous client threads targeting one seat in `test_concurrency.py` plus 10 threads sharing an `Idempotency-Key`. | **Live frontend error parsing mismatch** (see Section 7.2); **missing `Idempotency-Key` header in frontend live calls**; **missing SQL deliverables, report, and video for faculty submission** (Section 9). |

---

## 3. Current Architecture

### 3.1 Stack & Discovered Versions
- **Frontend (`frontend/package.json`):** React `^19.3.1`, React DOM `^19.3.1`, TanStack Query (`@tanstack/react-query`) `^5.107.1`, Vite `^8.3.6` (`@vitejs/plugin-react` `^6.3.0`), TypeScript `~7.0.2`. Node.js `v22.17.0`, npm `10.9.2`.
- **Backend (`backend/.venv` via `pip list`):** Python `3.13.5`, FastAPI `0.162.2`, Starlette `1.10.0`, Uvicorn `0.54.0`, SQLAlchemy `2.1.8`, Alembic `1.20.1`, Psycopg `3.3.8` (`psycopg-binary`), Pydantic `2.14.3`, `pydantic-settings` `2.16.2`, `pytest` `9.2.0`, `httpx` `0.28.1`.
- **Database:** PostgreSQL `17.4` running locally on Windows (`127.0.0.1:5433`, cluster data in `backend/.pgdata/`).

### 3.2 Architecture Diagram

```mermaid
flowchart LR
    subgraph Browser["Browser (http://localhost:5173)"]
        UI["React 19 + TanStack Query\nBookingPage / SeatGrid / Summary"]
        Client["src/api/client.ts\napiClient() -> /api/v1"]
    end

    subgraph DevProxy["Vite Dev Server (:5173)"]
        Proxy["vite.config.ts\nproxy /api -> 127.0.0.1:8000"]
    end

    subgraph Backend["FastAPI (:8000)"]
        Router["app/api/v1/router.py\nhealth | trips | reservations"]
        TripSvc["services/trips_service.py"]
        ResSvc["services/reservation_service.py\nSELECT FOR UPDATE + Lazy Expiry"]
        Idemp["services/idempotency.py\nSHA-256 + JSONB Replay"]
        Price["services/pricing.py\nDecimal Fare Engine"]
    end

    subgraph Postgres["PostgreSQL 17.4 (:5433)"]
        Trips["trips / coaches / seats"]
        Inv["trip_seats\n(Authoritative Inventory)"]
        Res["reservations\n(uq_active_trip_seat +\nfk_reservations_trip_seat_inventory)"]
        IdempTbl["idempotency_records"]
        Outbox["outbox_events\n(PENDING rows written)"]
    end

    UI --> Client --> Proxy --> Router
    Router --> TripSvc --> Trips
    TripSvc --> Inv
    Router --> ResSvc
    ResSvc --> Idemp --> IdempTbl
    ResSvc --> Price
    ResSvc --> Inv
    ResSvc --> Res
    ResSvc --> Outbox
```

### 3.3 Request, Transaction & Concurrency Flow
1. **Frontend -> API Communication:** `frontend/.env` sets `VITE_USE_MOCK_DATA=false` and `VITE_API_BASE_URL=/api/v1`. Requests to `/api/v1/...` are proxied by Vite (`frontend/vite.config.ts`) to `http://127.0.0.1:8000`.
2. **Transaction Boundaries:** Synchronous SQLAlchemy `SessionLocal` (`autocommit=False`, `autoflush=False`, `expire_on_commit=False`) injects a session per request via `get_db()` (`app/db/session.py`). Service functions commit explicitly once all inventory updates, reservation mutations, outbox inserts, and idempotency records are staged.
3. **Concurrency Control & Locking Order (`app/services/reservation_service.py`):**
   - `create_reservation_hold`: resolves/creates `User` safely using a savepoint (`session.begin_nested()`), optionally verifies `idempotency_records` (`FOR UPDATE`), locks `trip_seats` (`SELECT ... FOR UPDATE`), checks `BOOKED`/`DISABLED`/active `HELD` (performing lazy expiration if `held_expires_at < clock_timestamp()`), computes fare via `calculate_pricing`, creates `Reservation(status='HELD', ...)`, updates `TripSeat(status='HELD', version += 1)`, writes `OutboxEvent('RESERVATION_HELD')`, writes `IdempotencyRecord('SUCCEEDED')`, and commits. Any `IntegrityError` (e.g., partial unique index `uq_active_trip_seat`) rolls back and returns `409 Conflict`.
   - `confirm_reservation`: looks up reservation, locks `trip_seats` **first** (`FOR UPDATE`), locks `reservations` **second** (`FOR UPDATE`), checks expiration (if expired, commits `EXPIRED` + `AVAILABLE` and raises `410 Gone`), promotes to `CONFIRMED` + `BOOKED`, writes `OutboxEvent('RESERVATION_CONFIRMED')`, and commits.
   - `cancel_reservation`: locks `trip_seats` **first**, `reservations` **second**, rejects `CONFIRMED` reservations (`400 Bad Request`), otherwise sets `CANCELLED` + `AVAILABLE`, writes `OutboxEvent('RESERVATION_CANCELLED')`, and commits.
4. **Idempotency Mechanism (`app/services/idempotency.py`):** When header `Idempotency-Key` is provided to `POST /api/v1/reservations`, `compute_request_hash` hashes canonical sorted JSON (`separators=(",", ":")`) via SHA-256. Lookup locks `(user_id, idempotency_key)` with `FOR UPDATE`: `STARTED` -> `409`, hash mismatch -> `422`, `SUCCEEDED` + matching hash -> replays `stored_response` JSONB.

---

## 4. Repository Map

> **Important Note on SQL & Root README Files:** There are currently **no `.sql` script files** anywhere in `D:\DBMS_Project\`, and **no root `D:\DBMS_Project\README.md`**. All schema DDL lives in SQLAlchemy models and Alembic Python migration scripts.

| Path | Purpose | Key Files / Entry Points |
| :--- | :--- | :--- |
| `.agents/skills/` | Agent design skills (`frontend-design`, `seatlock-product-design`). | `seatlock-product-design/SKILL.md`, `design-tokens.md`, `preview-booking.html` |
| `docs/` | Root architecture & API documentation. | `api-contracts.md`, `database-design.md`, `database-invariants.md`, **`PROJECT_HANDOFF.md`** (this file) |
| `frontend/` | React + TypeScript + Vite client application. | `package.json`, `vite.config.ts`, `.env`, `tsconfig.json`, `index.html`, `test-e2e.mjs` (Edge CDP mock-mode script), `docs/api-contracts.md` |
| `frontend/src/` | Frontend source code. | `main.tsx`, `App.tsx` (tab routing + `QueryClientProvider`), `types/index.ts` |
| `frontend/src/api/` | Typed HTTP wrapper & React Query key factory. | `client.ts` (`apiClient`, `SeatLockApiError`), `trips.ts`, `reservations.ts`, `queryKeys.ts` |
| `frontend/src/lib/` | Shared domain logic & formatters. | `pricing.ts` (`calculatePricing`), `seatClassification.ts`, `formatters.ts` |
| `frontend/src/features/booking/` | Customer booking & seat selection feature. | `BookingPage.tsx`, `TripSearchForm.tsx`, `TripCard.tsx`, `CoachSelector.tsx`, `SeatGrid.tsx`, `SeatCell.tsx`, `SeatLegend.tsx`, `BookingSummaryPanel.tsx`, `HoldCountdown.tsx`, `BookingConfirmation.tsx` |
| `frontend/src/components/` | Shared layout & UI primitives. | `layout/AppShell.tsx`, `layout/TopNav.tsx`, `ui/{Badge,Button,DemoBanner,EmptyState,ErrorMessage,Skeleton,Spinner}.tsx` |
| `frontend/src/hooks/` & `mocks/` & `styles/` | Countdown hook, deterministic mock fixtures, CSS tokens. | `hooks/useHoldTimer.ts`, `mocks/{trips,seats}.ts`, `styles/{tokens,global}.css` |
| `backend/` | FastAPI + SQLAlchemy + Alembic + Pytest service. | `requirements.txt`, `alembic.ini`, `pytest.ini`, `Dockerfile`, `docker-compose.yml`, `README.md`, `.env`, `.env.example`, `.pgdata/` (local PostgreSQL data dir, gitignored) |
| `backend/app/` | Application core, models, schemas, routers, services. | `main.py` (FastAPI app, CORS, router mount), `core/{config,logging}.py`, `db/{base,session}.py` |
| `backend/app/db/models/` | SQLAlchemy 2.x relational models (8 tables). | `user.py`, `trip.py`, `coach.py`, `seat.py`, `trip_seat.py`, `reservation.py`, `idempotency.py`, `outbox.py` |
| `backend/app/api/v1/` | Versioned REST endpoints under `/api/v1`. | `router.py`, `endpoints/{health,trips,reservations}.py` |
| `backend/app/schemas/` | Pydantic v2 request/response schemas. | `common.py`, `health.py`, `trips.py`, `reservations.py` |
| `backend/app/services/` | Pricing, idempotency, trip search, and reservation engine. | `pricing.py`, `idempotency.py`, `trips_service.py`, `reservation_service.py` |
| `backend/alembic/` | Schema migration environment and revisions. | `env.py`, `versions/e8e26850d005_initial_schema.py`, `versions/3d738e3df671_add_composite_fk_reservation_trip_seat.py` |
| `backend/scripts/` | Database seeding and live API flow check. | `seed.py` (deterministic 2-train / 240-seat seeder), `test_live_flow.py` |
| `backend/tests/` | Automated Pytest suite targeting `seatlock_test`. | `conftest.py`, `test_health.py`, `test_models.py`, `test_partial_unique_index.py`, `test_api_trips.py`, `test_api_reservations.py`, `test_concurrency.py` |

---

## 5. Database Context

### 5.1 Tables, Columns, Keys, Constraints & Indexes

All 8 tables are defined in `backend/app/db/models/` and match Alembic revisions `e8e26850d005` + `3d738e3df671`:

1. **`users`** (`app/db/models/user.py`) — Customer accounts.
   - Columns: `id` (`UUID`, PK), `full_name` (`VARCHAR(255)`), `email` (`VARCHAR(255)`, unique index `ix_users_email`), `phone_number` (`VARCHAR(50)`, nullable), `created_at` (`TIMESTAMPTZ`), `updated_at` (`TIMESTAMPTZ`).
   - Relationships: 1:N `reservations`, 1:N `idempotency_records`.

2. **`trips`** (`app/db/models/trip.py`) — Scheduled train journeys.
   - Columns: `id` (`UUID`, PK), `train_number` (`VARCHAR(20)`, indexed), `train_name` (`VARCHAR(255)`), `origin_station_code` (`VARCHAR(10)`, indexed), `destination_station_code` (`VARCHAR(10)`, indexed), `departure_timestamp` (`TIMESTAMPTZ`), `arrival_timestamp` (`TIMESTAMPTZ`), `travel_date` (`DATE`, indexed), `base_fare` (`NUMERIC(10, 2)`), `currency` (`VARCHAR(3)`, default `INR`), `created_at`, `updated_at`.
   - Composite index: `ix_trips_origin_dest_date (origin_station_code, destination_station_code, travel_date)`.
   - Relationships: 1:N `coaches`, 1:N `trip_seats`, 1:N `reservations`.

3. **`coaches`** (`app/db/models/coach.py`) — Carriages attached to a specific trip.
   - Columns: `id` (`UUID`, PK), `trip_id` (`UUID`, FK -> `trips.id ON DELETE CASCADE`, indexed), `coach_code` (`VARCHAR(10)`), `travel_class` (`VARCHAR(10)`), `capacity` (`INTEGER`), `rows` (`INTEGER`), `columns_per_row` (`INTEGER`), `layout_pattern` (`VARCHAR(50)`), `created_at`.
   - Constraints: `uq_trip_coach UNIQUE (trip_id, coach_code)`, `ck_coach_capacity_positive (capacity > 0)`, `ck_coach_rows_positive (rows > 0)`, `ck_coach_columns_positive (columns_per_row > 0)`.

4. **`seats`** (`app/db/models/seat.py`) — Physical seat layout definitions per coach.
   - Columns: `id` (`UUID`, PK), `coach_id` (`UUID`, FK -> `coaches.id ON DELETE CASCADE`, indexed), `seat_number` (`VARCHAR(10)`), `row_number` (`INTEGER`), `column_code` (`VARCHAR(5)`), `berth_classification` (`VARCHAR(20)`), `created_at`.
   - Constraints: `uq_coach_seat_number UNIQUE (coach_id, seat_number)`, `ck_seat_berth_classification` (`IN ('WINDOW', 'MIDDLE', 'AISLE', 'SIDE_LOWER', 'SIDE_UPPER')`), `ck_seat_row_positive (row_number > 0)`.

5. **`trip_seats`** (`app/db/models/trip_seat.py`) — Authoritative live seat inventory & lock target.
   - Columns: `id` (`UUID`, PK), `trip_id` (`UUID`, FK -> `trips.id ON DELETE CASCADE`, indexed), `seat_id` (`UUID`, FK -> `seats.id ON DELETE CASCADE`, indexed), `status` (`VARCHAR(20)`), `fare_surcharge` (`NUMERIC(10, 2)`), `held_expires_at` (`TIMESTAMPTZ`, nullable), `version` (`INTEGER`, default `1`), `created_at`, `updated_at`.
   - Constraints & Indexes: `uq_trip_seat_inventory UNIQUE (trip_id, seat_id)`, `ck_trip_seat_status` (`IN ('AVAILABLE', 'HELD', 'BOOKED', 'DISABLED')`), `ix_trip_seats_status_lookup (trip_id, status)`.

6. **`reservations`** (`app/db/models/reservation.py`) — Customer booking & financial ledger.
   - Columns: `id` (`UUID`, PK), `reservation_reference` (`VARCHAR(32)`, unique index `ix_reservations_reservation_reference`), `user_id` (`UUID`, FK -> `users.id ON DELETE RESTRICT`), `trip_id` (`UUID`, FK -> `trips.id ON DELETE RESTRICT`), `seat_id` (`UUID`, FK -> `seats.id ON DELETE RESTRICT`), `status` (`VARCHAR(20)`), `hold_expiration_timestamp` (`TIMESTAMPTZ`, nullable), `confirmation_timestamp` (`TIMESTAMPTZ`, nullable), `cancellation_timestamp` (`TIMESTAMPTZ`, nullable), `base_fare`, `seat_surcharge`, `reservation_fee`, `service_charge`, `total_amount` (all `NUMERIC(10, 2)`), `currency` (`VARCHAR(3)`), `created_at`, `updated_at`.
   - Constraints & Critical Partial Index:
     - `fk_reservations_trip_seat_inventory`: `FOREIGN KEY (trip_id, seat_id) REFERENCES trip_seats (trip_id, seat_id) ON DELETE RESTRICT` (migration `3d738e3df671`).
     - `ck_reservation_status`: `status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')`.
     - `uq_active_trip_seat`: `CREATE UNIQUE INDEX uq_active_trip_seat ON reservations (trip_id, seat_id) WHERE status IN ('HELD', 'CONFIRMED')`. Allows unlimited `EXPIRED`/`CANCELLED` historical rows for auditing while mathematically forbidding two active rows for the same seat.

7. **`idempotency_records`** (`app/db/models/idempotency.py`) — Retry deduplication log.
   - Columns: `id` (`UUID`, PK), `user_id` (`UUID`, FK -> `users.id ON DELETE CASCADE`, indexed), `idempotency_key` (`VARCHAR(255)`), `request_hash` (`VARCHAR(64)`), `processing_status` (`VARCHAR(20)`), `stored_response` (`JSONB`, nullable), `reservation_id` (`UUID`, FK -> `reservations.id ON DELETE SET NULL`, nullable), `created_at`, `updated_at`.
   - Constraints: `uq_user_idempotency_key UNIQUE (user_id, idempotency_key)`, `ck_idempotency_processing_status` (`IN ('STARTED', 'SUCCEEDED', 'FAILED')`).

8. **`outbox_events`** (`app/db/models/outbox.py`) — Transactional domain event queue.
   - Columns: `id` (`UUID`, PK), `event_type` (`VARCHAR(100)`, indexed), `aggregate_id` (`VARCHAR(100)`, indexed), `payload` (`JSONB`), `processing_status` (`VARCHAR(20)`), `retry_count` (`INTEGER`), `created_at` (indexed), `processed_at` (`TIMESTAMPTZ`, nullable).
   - Constraints & Indexes: `ck_outbox_processing_status` (`IN ('PENDING', 'PROCESSING', 'PUBLISHED', 'FAILED')`), `ix_outbox_pending_events (processing_status, created_at)`.

### 5.2 Normalization Decisions & Compromises
- **3NF Alignment:** Repeating groups are eliminated across `trips` -> `coaches` -> `seats` -> `trip_seats`.
- **Intentional Denormalization / Audit Snapshots:**
  - `reservations` stores `base_fare`, `seat_surcharge`, `reservation_fee`, `service_charge`, and `total_amount` directly on the booking row rather than deriving them later via joins to `trips` and `trip_seats`. This guarantees historical financial immutability if future base fares change.
  - `trips` stores string station codes (`NDLS`, `NZM`, `MMCT`, `CSMT`) directly without a `stations` lookup table (`trips_service.STATION_METADATA` holds display names/cities in Python).
  - `coaches` belong to a `trip_id` directly rather than linking through a reusable `coach_templates` catalog; simple for per-trip inventory isolation, though seat rows repeat across trips.

### 5.3 Seed Data (`backend/scripts/seed.py`) & Record Counts
Because PostgreSQL was not started during this read-only handoff, live row counts in `seatlock_dev` were **not** queried. From `backend/scripts/seed.py`, deterministic seeding creates:
- `users`: **4** sample users (`arjun.mehta@example.com`, `priya.sharma@example.com`, `rohan.verma@example.com`, `ananya.iyer@example.com`).
- `trips`: **2** trips on `2026-11-10` — Train `12951` (`NDLS -> MMCT`, base fare `₹1100.00`) and Train `12953` (`NZM -> MMCT`, base fare `₹1050.00`).
- `coaches`: **6** coaches (3 per trip: `B1` 48 seats `2A`, `B2` 48 seats `2A`, `A1` 24 seats `1A`).
- `seats`: **240** seats (120 per trip).
- `trip_seats`: **240** inventory rows. Per trip, Coach `B2` seeds `3A`, `3B`, `7D` as `BOOKED`; `2E`, `4F` as `HELD` (+10 min); `8E` as `DISABLED`; remaining seats `AVAILABLE`.
- `reservations`, `outbox_events`, `idempotency_records`: **0** rows created by `seed.py` (Note: `seed.py` marks `B2` seats `2E`, `4F`, `3A`, `3B`, `7D` directly in `trip_seats` without corresponding `reservations` rows! Also prior manual/scripted runs like `scripts/test_live_flow.py` may have added `reservations`, `outbox_events`, and `idempotency_records` in `seatlock_dev`).

---

## 6. Implementation Status Matrix

Status labels: `COMPLETE AND VERIFIED` | `IMPLEMENTED BUT NOT VERIFIED` | `PARTIALLY IMPLEMENTED` | `MOCK / SIMULATED` | `NOT IMPLEMENTED`

> **Verification Basis Note:** Pytest was **not** re-run during this read-only handoff (per instructions not to modify/execute DB state or start services). `COMPLETE AND VERIFIED` reflects features previously verified against live PostgreSQL + source inspection in the repo (`tests/` and `scripts/test_live_flow.py`); items where frontend/backend integration or UI behavior has gaps are marked honestly below.

| Feature / Area | Status | Evidence & Notes |
| :--- | :--- | :--- |
| **Trip search** | `COMPLETE AND VERIFIED` | `GET /api/v1/trips` (`app/api/v1/endpoints/trips.py`, `trips_service.list_trips`) supports exact codes and `ALL_DEL`/`ALL_BOM`; tested in `tests/test_api_trips.py::test_list_trips_exact_and_city_filtering`; wired in `frontend/src/api/trips.ts` & `TripSearchForm.tsx`. |
| **Trip details** | `COMPLETE AND VERIFIED` | `GET /api/v1/trips/{trip_id}` (`trips_service.get_trip_by_id`); tested in `tests/test_api_trips.py::test_get_trip_by_id`; `fetchTripById` exists in `frontend/src/api/trips.ts`. |
| **Coach selection** | `COMPLETE AND VERIFIED` | `GET /api/v1/trips/{trip_id}/coaches` (`trips_service.list_coaches_by_trip`); tested in `tests/test_api_trips.py::test_get_coaches_by_trip`; wired to `CoachSelector.tsx`. (Minor display quirk: `BookingSummaryPanel.tsx` prints `trip.travelClass` instead of `selectedCoach.coachClass`.) |
| **Seat inventory** | `COMPLETE AND VERIFIED` | `GET /api/v1/trips/{trip_id}/seats?coachId=...` returns live `trip_seats.status`; tested in `tests/test_api_trips.py::test_get_seats_by_coach`; rendered in `SeatGrid.tsx` (48-seat `2A` / 24-seat `1A`). Note: seeded `HELD` seats in `B2` are not lazily expired on `GET /seats`. |
| **Reservation holds** | `PARTIALLY IMPLEMENTED` | Backend `POST /api/v1/reservations` (`reservation_service.create_reservation_hold`) is complete and tested (`test_api_reservations.py`, `scripts/test_live_flow.py`). However, frontend `BookingPage.tsx` hardcodes passenger `"Arjun Mehta"` (no passenger form), `frontend/src/api/reservations.ts` does not send `Idempotency-Key`, and `client.ts` fails to unwrap FastAPI's `detail` error envelope. |
| **Reservation confirmation** | `PARTIALLY IMPLEMENTED` | Backend `POST /api/v1/reservations/{id}/confirm` (`reservation_service.confirm_reservation`) is complete and tested. Frontend `BookingConfirmation.tsx` works with API data, **but** UI copy still displays `"Reservation confirmed (Demo)"`, `"Not persisted in production PostgreSQL"`, and `"(Simulated)"`, and `confirmMutation` does not invalidate trip/seat queries immediately. |
| **Cancellation** | `COMPLETE AND VERIFIED` | `DELETE /api/v1/reservations/{id}` (`reservation_service.cancel_reservation`) releases active holds (`CANCELLED` / `AVAILABLE`) and rejects `CONFIRMED` cancellation with HTTP `400`; tested in `test_api_reservations.py`. Note: `BookingPage.tsx` coach-switch confirm clears local state without calling `cancelReservationHold`. |
| **Idempotency** | `PARTIALLY IMPLEMENTED` | Backend `app/services/idempotency.py` + `idempotency_records` handles replay (`201`) and payload mismatch (`422`) and is tested in `test_api_reservations.py` and 10-thread `test_concurrency.py::test_concurrent_same_idempotency_key`. **Not wired from frontend** (`reservations.ts` omits `Idempotency-Key`). |
| **Expiry handling** | `PARTIALLY IMPLEMENTED` | 10-minute window (`hold_expiration_timestamp`), lazy expiration on new hold (`test_lazy_expiration_on_new_hold`), and HTTP `410 Gone` on expired confirm (`test_confirmation_after_expiration_returns_410`) work. **Missing:** background sweeper job and lazy expiration during read endpoints (`GET /seats`, `GET /coaches`, `GET /trips`). |
| **Concurrency protection** | `COMPLETE AND VERIFIED` | `SELECT ... FOR UPDATE` on `trip_seats`, canonical lock order (`trip_seats` -> `reservations`), and PostgreSQL partial unique index `uq_active_trip_seat`. Proven by `test_partial_unique_index.py` and 50-thread stress test `test_concurrency.py::test_50_concurrent_holds_single_winner` (1 winner `201`, 49 `409`). |
| **My Reservations interface** | `NOT IMPLEMENTED` | Navigation tab `'reservations'` in `App.tsx` / `TopNav.tsx` renders `EmptyState` ("Scheduled for Build Stage 2"). No `GET /api/v1/reservations` list endpoint exists in backend. |
| **Operations dashboard** | `NOT IMPLEMENTED` | Navigation tab `'operations'` in `App.tsx` renders `EmptyState` ("Scheduled for Build Stage 3"). No backend analytics/metrics endpoints exist. |
| **Concurrency lab** | `NOT IMPLEMENTED` | Navigation tab `'simulation'` in `App.tsx` renders `EmptyState` ("Scheduled for Build Stage 4"). No backend simulation trigger endpoint exists (only Pytest `test_concurrency.py`). |
| **SQL query examples** | `NOT IMPLEMENTED` | No standalone `.sql` scripts (`schema.sql`, `seed.sql`, `queries.sql`) exist in the repository yet for faculty submission. |
| **Reports and documentation** | `PARTIALLY IMPLEMENTED` | `docs/api-contracts.md`, `docs/database-design.md`, `docs/database-invariants.md`, `frontend/docs/api-contracts.md`, and `backend/README.md` exist. **Missing:** Root `README.md`, 8–10 page faculty project report, SQL query outputs/screenshots, and presentation video. |

*(Note: No active feature is solely `MOCK / SIMULATED` now that `frontend/.env` sets `VITE_USE_MOCK_DATA=false`, though `frontend/src/mocks/` remains available if toggled to `true`, and `BookingConfirmation.tsx` / `DemoBanner.tsx` still contain leftover "Demo"/"Simulated" text.)*

---

## 7. Technical Decisions and Known Issues

### 7.1 Key Architectural Decisions
- **Why PostgreSQL 17:** Native support for **partial unique indexes**, JSONB (`idempotency_records`, `outbox_events`), strict `CHECK` constraints, `SELECT ... FOR UPDATE`, and `clock_timestamp()` accuracy.
- **Why SQLAlchemy 2.x + Alembic:** Explicit unit-of-work transaction control, declarative constraint naming (`fk_reservations_trip_seat_inventory`, `uq_active_trip_seat`), and repeatable versioned migrations. Synchronous SQLAlchemy avoids async greenlet/driver complexity for an academic DBMS engine.
- **Why `SELECT ... FOR UPDATE` + Partial Unique Index Together:** `FOR UPDATE` serializes concurrent requests on existing `trip_seats` rows cleanly in queue; `uq_active_trip_seat` serves as the unbreakable storage-level safety net preventing double active inserts in `reservations`.
- **Why Inventory & Reservation States Are Separate:** `trip_seats` answers *"Can someone book this berth right now?"* (`AVAILABLE | HELD | BOOKED | DISABLED`), while `reservations` preserves historical financial/booking records (`HELD | CONFIRMED | EXPIRED | CANCELLED`).
- **How Deadlocks Are Prevented:** Every mutating operation (`create_reservation_hold` expiry path, `confirm_reservation`, `cancel_reservation`) acquires locks in one fixed order: **`trip_seats` row first, then `reservations` row**.

### 7.2 Known Bugs, Limitations & Technical Debt (Do Not Overlook)
1. **Frontend Error Envelope Mismatch (`frontend/src/api/client.ts` vs `backend/app/main.py`):**
   - Backend raises `HTTPException(detail={"code": "...", "message": "...", "details": ...})`, which FastAPI serializes under a top-level `"detail"` wrapper (`{"detail": {"code": ...}}`).
   - `apiClient()` (`frontend/src/api/client.ts` lines 42–54) reads `errorBody.message` and `errorBody.code` directly at root level instead of `errorBody.detail?.message`. Thus `409 Conflict` / `404` / `410` UI alerts fall back to generic `"Request failed with status 409"`.
2. **Stale `DemoBanner` and "Demo/Simulated" Copy in Live Mode:**
   - `AppShell.tsx` unconditionally renders `<DemoBanner />` (`"Demo environment — running with realistic mock data..."`) even when `VITE_USE_MOCK_DATA=false`.
   - `BookingConfirmation.tsx` still displays `"Reservation confirmed (Demo)"`, `"Simulated Reservation Reference"`, `"Not persisted in production PostgreSQL."`, and `"(Simulated)"` for real PostgreSQL bookings.
3. **Frontend Omits `Idempotency-Key` & Passenger Form:**
   - `createReservationHold` (`frontend/src/api/reservations.ts` lines 79–82) sends `POST /reservations` without an `Idempotency-Key` header.
   - `BookingPage.tsx` (lines 114–117) and `BookingSummaryPanel.tsx` (line 99) hardcode `"Arjun Mehta"` / `"arjun@example.com"`.
4. **Orphan Hold Risk on Coach Switch & Refresh Volatility:**
   - `BookingPage.tsx` lines 326–329 prompt before switching coaches during an active hold, then clear `activeHold` locally **without** calling `cancelReservationHold(...)`, leaving the seat locked in PostgreSQL until the 10-minute expiry.
   - `activeHold` only lives in React state (`useState`), so refreshing the browser loses UI state for the hold.
5. **Seeded `HELD` / `BOOKED` Inventory Lack Backing `reservations` Rows (`scripts/seed.py`):**
   - `seed.py` sets seats `3A`, `3B`, `7D` (`BOOKED`) and `2E`, `4F` (`HELD`) in `B2` directly on `trip_seats` without inserting matching `reservations` rows. If an admin queries `JOIN reservations`, those seeded seats have no owner row; additionally, `2E`/`4F` will lazily expire once 10 minutes pass after seeding, though `GET /trips/{id}/seats` does not clean them up on read.
6. **Class Label & Filter Mismatch:**
   - `trips_service.trip_to_response` picks `"2A"` if `"2A"` is among the trip's coaches (`A1` is `1A`), so filtering by `travelClass=1A` still returns the trip labeled `travelClass: "2A"`, and `BookingSummaryPanel.tsx` line 118 prints `trip.travelClass` instead of the selected coach's class (`selectedCoach.coachClass`).
7. **Unused / Unfinished Components & Files:**
   - `outbox_events` has no background dispatcher/worker (`processing_status` stays `PENDING`).
   - `trip_seats.version` increments on updates, though concurrency uses pessimistic locking (`FOR UPDATE`) rather than optimistic `WHERE version = ...`.
   - `app/schemas/common.py` (`ErrorResponse`, `ErrorDetails`) is defined but unused in endpoints.
   - `idempotency.py` uses deprecated `status.HTTP_422_UNPROCESSABLE_ENTITY` (triggers Starlette deprecation warning in Pytest).
   - Several `.png` screenshots (`preview.png`, `mobile-preview*.png`, `regression-verified.png`) sit directly in `frontend/`.
8. **Doc Drift in `docs/api-contracts.md`:**
   - Uses sample IDs (`TRP-12951-20261110`, `SEAT-B2-1E`) from mock mode rather than real UUIDs, shows `paymentReference` on confirm (backend expects `paymentMethod` / `transactionReference`), and omits `"detail"` wrapper on error payloads.

---

## 8. Current Development Environment

### 8.1 Installed Runtimes
- **Python:** `3.13.5` (virtual environment at `D:\DBMS_Project\backend\.venv`)
- **Node.js / npm:** `v22.17.0` / `10.9.2`
- **PostgreSQL:** `17.4` (`C:\Program Files\PostgreSQL\17\bin\postgres.exe`)

### 8.2 Local PostgreSQL vs. Docker Desktop
- **Local PostgreSQL (Active Workflow):** Because Docker Desktop was unavailable on this machine, a local PostgreSQL 17 cluster was initialized at `D:\DBMS_Project\backend\.pgdata` listening on **`127.0.0.1:5433`** with two databases:
  - **`seatlock_dev`** — development database (`DATABASE_URL`)
  - **`seatlock_test`** — isolated test database (`TEST_DATABASE_URL`)
- **Docker Configuration (`backend/docker-compose.yml` & `Dockerfile`):** Provided for containerized deployment (`postgres:17-alpine` mapped to host port `5433`, FastAPI on `8000`). **Do not assume Docker is running** unless started explicitly; use the local `postgres.exe` cluster for native Windows development.

### 8.3 Environment Configuration (Secrets Redacted)
- **`backend/.env`** (gitignored; template in `backend/.env.example`):
  - `ENVIRONMENT=development`, `LOG_LEVEL=INFO`, `API_V1_PREFIX=/api/v1`
  - `POSTGRES_SERVER=127.0.0.1`, `POSTGRES_PORT=5433`, `POSTGRES_USER=<POSTGRES_USER>`, `POSTGRES_PASSWORD=<POSTGRES_PASSWORD>`, `POSTGRES_DB=seatlock_dev`
  - `DATABASE_URL=postgresql+psycopg://<POSTGRES_USER>:<POSTGRES_PASSWORD>@127.0.0.1:5433/seatlock_dev`
  - `TEST_DATABASE_URL=postgresql+psycopg://<POSTGRES_USER>:<POSTGRES_PASSWORD>@127.0.0.1:5433/seatlock_test`
  - `CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]`
- **`frontend/.env`**:
  - `VITE_USE_MOCK_DATA=false`
  - `VITE_API_BASE_URL=/api/v1`
- **Vite Reverse Proxy (`frontend/vite.config.ts`):** Dev server binds `0.0.0.0:5173` (`strictPort: true`) and proxies `/api` -> `http://127.0.0.1:8000`.

### 8.4 Exact Commands (PowerShell 5.1 Compatible)

Start local PostgreSQL 17:
```powershell
& "C:\Program Files\PostgreSQL\17\bin\postgres.exe" -D "D:\DBMS_Project\backend\.pgdata"
```

Run migrations & seed development DB (from `D:\DBMS_Project\backend`):
```powershell
& "D:\DBMS_Project\backend\.venv\Scripts\alembic.exe" upgrade head
& "D:\DBMS_Project\backend\.venv\Scripts\python.exe" scripts/seed.py
```

Run backend server (port `8000`):
```powershell
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000 --reload
```

Run frontend dev server (port `5173`):
```powershell
cd D:\DBMS_Project\frontend
npm run dev -- --host 0.0.0.0
```

Run backend test suite (27 tests against `seatlock_test`):
```powershell
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\pytest.exe" -v
```

Run frontend TypeScript check + production build:
```powershell
cd D:\DBMS_Project\frontend
npm run build
```

---

## 9. Faculty Submission Requirements — STRICT PROJECT SCOPE

- **Faculty:** Dr. Surya Prakash
- **Deadline:** **12 December 2026**
- **Marks:** **100**
- **Submission Format:** **One ZIP file** containing:
  1. Project presentation video (objectives, database design, key features, live working demo).
  2. An **8–10 page project report** following the exact 8-section structure below.
  3. Complete **commented source code**.
  4. **SQL scripts**.
  5. **README** (software requirements, DB configuration, setup, execution instructions).
  6. Other relevant files.

### Evaluation Against Current SeatLock State

| Faculty Requirement | Status | Gap Analysis |
| :--- | :--- | :--- |
| **8–10 Page Report: 1. Title Page** | **MISSING** | Needs formal title page for DBMS project submission. |
| **8–10 Page Report: 2. Abstract (150–200 words)** | **MISSING** | Needs concise 150–200 word academic abstract. |
| **8–10 Page Report: 3. Introduction** | **PARTIAL** | Problem & motivation exist in `docs/database-design.md`; needs formatting as report prose. |
| **8–10 Page Report: 4. Database Design (ER diagram, Relational schema, PK/FK, 1NF/2NF/3NF normalization)** | **PARTIAL** | `docs/database-design.md` already has a Mermaid ERD and table schemas; **missing explicit 1NF / 2NF / 3NF normalization analysis & functional dependencies**. |
| **8–10 Page Report: 5. Database Implementation (PostgreSQL, `CREATE TABLE`, constraints, sample `INSERT`s, screenshots)** | **PARTIAL** | Real implementation exists in PostgreSQL 17 + Alembic migrations; **missing exported SQL DDL/INSERT listings and database implementation screenshots (`psql` / pgAdmin / terminal output)**. |
| **8–10 Page Report: 6. SQL Queries & Results (5–6 meaningful queries: `SELECT`/`WHERE`, multi-table `JOIN`s, aggregates, nested subqueries, `UPDATE` & `DELETE` — each with output)** | **MISSING** | **Critical Gap:** No SQL query script or captured query execution outputs exist yet. Must write & run 6+ real queries against `seatlock_dev` and capture outputs. |
| **8–10 Page Report: 7. Conclusion & 8. References** | **MISSING** | Needs conclusion summarizing concurrency results and formal references. |
| **Deliverable 3: Complete Commented Source Code** | **PARTIAL** | Code is modular and has docstrings, but source code should be reviewed for clear comments and exclude `.venv/`, `node_modules/`, `.pgdata/`, and `.env` secrets when zipping. |
| **Deliverable 4: SQL Scripts** | **MISSING** | **Critical Gap:** Create clean standalone scripts (e.g., `sql/01_schema.sql`, `sql/02_seed.sql`, `sql/03_queries.sql`) directly matching the Alembic schema so evaluators can run them directly in `psql`. |
| **Deliverable 5: Root README** | **MISSING** | Only `backend/README.md` exists. Must create root `D:\DBMS_Project\README.md` covering full-stack software requirements, DB config, setup, and run steps. |
| **Deliverable 1: Presentation Video** | **MISSING** | Must be recorded once demo fixes and SQL verification are ready. |

**Scope Guardrail:** Because the deadline is **12 December 2026**, do **not** spend time building out-of-scope enterprise features (e.g., Kafka outbox consumers, authentication/JWT systems, payment gateways, or full Operations/Concurrency Lab dashboards unless needed for the video). Focus strictly on fixing the user-visible live-booking bugs (Section 7.2 items 1–3) so the live app works cleanly in the presentation video, plus producing the SQL scripts, root README, and 8–10 page report deliverables.

---

## 10. Instructions for OpenAI Codex — Continuing SeatLock

> **Notice to Codex:** **Inspect the actual repository independently before making assumptions or edits.** Read the live files in `D:\DBMS_Project\`, check running processes/ports, and run `pytest` yourself rather than blindly trusting this handoff.

### 10.1 Project Objectives & Architecture Summary
- SeatLock is an ACID-compliant railway seat reservation system demonstrating relational normalization, row-level locking (`SELECT ... FOR UPDATE`), partial unique indexes (`uq_active_trip_seat`), composite foreign keys (`fk_reservations_trip_seat_inventory`), and transactional state management.
- Frontend: `frontend/` (React 19 + Vite 8 + TypeScript + TanStack Query, proxying `/api` -> `127.0.0.1:8000`).
- Backend: `backend/` (FastAPI + synchronous SQLAlchemy 2.x + Alembic + Psycopg 3 -> PostgreSQL 17 on port `5433`).

### 10.2 Files Requiring Special Care
- `backend/app/db/models/reservation.py` — Houses `uq_active_trip_seat` and `fk_reservations_trip_seat_inventory`. **Never drop or weaken these constraints.**
- `backend/app/services/reservation_service.py` — Enforces canonical lock order (`trip_seats` first, then `reservations`) and server-side `Decimal` pricing. Preserve lock order in any new mutating functions.
- `backend/alembic/versions/` — Do **not** rewrite existing applied migrations (`e8e26850d005`, `3d738e3df671`); create new migrations if schema changes are needed.
- `frontend/src/lib/pricing.ts` & `backend/app/services/pricing.py` — Both enforce `Total = Base + BerthModifier + 50 + 100`. Keep them identical.
- `frontend/src/styles/tokens.css` & `.agents/skills/seatlock-product-design/SKILL.md` — Light-theme-only visual specification (`#F8FAFC` background, `#356AE6` accent). Do not redesign the UI.

### 10.3 Existing Tests That Must Not Be Broken
Run `& "D:\DBMS_Project\backend\.venv\Scripts\pytest.exe" -v` (requires PostgreSQL on `5433` with `seatlock_test`):
- `test_health.py` (1)
- `test_models.py` (12 — includes `test_composite_foreign_key_reservation_trip_seat`)
- `test_partial_unique_index.py` (2 — Invariant A enforcement & audit history)
- `test_api_trips.py` (4 — station/city filters, coaches, seats)
- `test_api_reservations.py` (6 — lifecycle, cancellation, disabled seat, idempotency, lazy expiry, 410 on expired confirm)
- `test_concurrency.py` (2 — 50-thread single winner stress test + 10-thread idempotency key test)
**Total:** 27 tests.

### 10.4 Database Safety & Coding Conventions
- **Database Safety:** Never run `DROP DATABASE` or destructive scripts against `seatlock_dev` without intending to re-seed (`python scripts/seed.py`). Never expose `.env` credentials in committed files, SQL scripts, or docs.
- **Coding Conventions:** Keep all backend endpoints under `/api/v1`; keep all frontend HTTP calls in `frontend/src/api/`; keep `SeatInventoryStatus` (`AVAILABLE`, `HELD`, `BOOKED`, `DISABLED`) distinct from `ReservationStatus` (`HELD`, `CONFIRMED`, `EXPIRED`, `CANCELLED`); use `Decimal` for currency on backend.
- **Windows Shell Note:** Commands in PowerShell 5.1 cannot use `&&`; use `;` and check `$LASTEXITCODE`.

### 10.5 Work Completed vs. Immediate Next Priorities
- **Completed:** Stage 1 DB schema & migrations; Stage 2 reservation engine, row locking, idempotency, lazy expiry on hold/confirm, 27 backend tests, live frontend API proxy wiring.
- **Immediate Priorities (Ordered for the 12 Dec 2026 Faculty Deadline):**
  1. **Fix live booking demo polish & error handling (minimal code touch):**
     - Unwrap FastAPI `detail` error responses (either via FastAPI `@app.exception_handler(HTTPException)` in `backend/app/main.py` or parsing `errorBody.detail` in `frontend/src/api/client.ts`).
     - Update `DemoBanner.tsx` / `AppShell.tsx` and `BookingConfirmation.tsx` so live mode (`VITE_USE_MOCK_DATA=false`) displays honest PostgreSQL persistence messaging instead of `"Demo"` / `"Simulated"`.
     - Optionally pass a generated `Idempotency-Key` in `frontend/src/api/reservations.ts` and add a simple passenger name/email input (or keep default) + clean hold release on coach switch.
  2. **Create standalone SQL scripts (`sql/`):** Export/write `CREATE TABLE` DDL, constraints/indexes, sample `INSERT`s, and 6+ demonstrated queries (`SELECT`/`WHERE`, multi-table `JOIN`, `GROUP BY`/aggregates, nested subqueries, `UPDATE`, `DELETE`) and run them against `seatlock_dev` to capture real outputs/screenshots.
  3. **Write root `README.md`:** Software requirements, PostgreSQL configuration, migrations, seeding, backend/frontend run commands, and test verification steps.
  4. **Compile the 8–10 Page Faculty Report & Presentation Video:** Include ER diagram, relational schema, 1NF/2NF/3NF justification, `CREATE TABLE` + constraints, query outputs, DB screenshots, concurrency proof (50-thread test), and package everything (excluding `.venv`, `node_modules`, `.pgdata`, `.env`) into the final submission ZIP.
