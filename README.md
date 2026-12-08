# SeatLock — Concurrency-Safe Railway Seat Allocation & Reservation Platform

**Team:** Abhinav Mishra (`24AI004`) & Aman Sharma (`24AI010`)  
**Course:** Database Management Systems (DBMS) Project  

---

## 1. Project Overview
SeatLock is a concurrency-safe railway reservation and seat allocation system designed around **PostgreSQL 17.4** as the single authoritative source of truth. Rather than relying on application-level checks alone, SeatLock guarantees zero double-bookings under simultaneous contention using ACID transactions, pessimistic row locking (`SELECT ... FOR UPDATE`), canonical lock ordering, a PostgreSQL partial unique index (`uq_active_trip_seat`), and composite foreign keys (`fk_reservations_trip_seat_inventory`).

## 2. Features
- **Authentication & Role-Based Access Control (RBAC):** PostgreSQL-backed registration, login, and logout (`users` with `scrypt` password hashing + `user_sessions` storing SHA-256 bearer tokens), per-user reservation ownership checks, and `OPERATOR` role gating on `/operations/*`.
- **Trip Search & Coach Layout:** Exact station (`NDLS`, `NZM`, `MMCT`, `CSMT`) and city-group (`ALL_DEL`, `ALL_BOM`) filtering; real-time 48-seat (`2A`) and 24-seat (`1A`) coach grids.
- **Concurrency-Safe 10-Minute Seat Holds:** Atomic inventory claim (`trip_seats`) paired with `reservations` insertion.
- **Scoped Idempotency:** `Idempotency-Key` scoped per `(user_id, idempotency_key)` with SHA-256 request body hashing and JSONB response replay (`422` on payload mismatch).
- **Local Payment Simulator:** Supports simulated card/UPI `SUCCESS` and `FAILURE` outcomes (`payment_attempts` audit log); failed payments return HTTP `402` and keep the hold active; late payments after expiry return HTTP `410` and never resurrect an expired hold.
- **Hold Expiry & Transactional Outbox Workers:** Batched `SKIP LOCKED` background workers (`app.workers.expiry_worker` and `app.workers.outbox_worker`) plus lazy expiration on hold/confirm.
- **My Reservations & Browser Recovery:** View booking history across passengers or lookup by reference (`SL-...`), confirm/fail payment, release active holds, and recover active holds seamlessly across browser refreshes.
- **Operations & Invariants Dashboard:** Live PostgreSQL inventory/reservation/payment/outbox ledger, real-time SQL invariant checks, manual expiry/outbox worker triggers, and seat maintenance toggle (`DISABLED` / `AVAILABLE`).
- **Interactive Concurrency Lab:** Launch live multi-threaded PostgreSQL contention races (`hot_seat`, `idempotency_storm`, and 3-strategy comparisons) directly from the browser with measured latency percentiles and invariant verification.
- **Comparative Concurrency Benchmark Suite:** Reproducible CLI comparison of `SELECT FOR UPDATE`, `Conditional Atomic UPDATE`, and `SERIALIZABLE + Retry` across 4 contention scenarios with raw CSV/JSON outputs and SVG charts.

## 3. Architecture
```
Browser (React 19 + TypeScript + TanStack Query, :5173)
   └── Vite /api proxy ──> FastAPI (:8000, /api/v1)
                              ├── trips_service.py (read queries + IST formatting)
                              ├── reservation_service.py (FOR UPDATE + lazy expiry)
                              ├── payment_simulator.py (local payment outcomes)
                              ├── idempotency.py (SHA-256 + JSONB replay)
                              └── pricing.py (Decimal single source of truth)
                                    │
                                    ▼
                        PostgreSQL 17.4 (:5433)
                 (seatlock_dev / seatlock_test)
```
See [`docs/architecture.md`](docs/architecture.md) and [`docs/database_design.md`](docs/database_design.md) for full details.

## 4. Technology Stack
- **Frontend:** React `^19.3.1`, TypeScript `~7.0.2`, Vite `^8.3.6`, TanStack Query `^5.107.1`, Node.js `v22.17.0`.
- **Backend:** Python `3.13.5`, FastAPI `0.162.2`, SQLAlchemy `2.1.8`, Alembic `1.20.1`, Psycopg `3.3.8`, Pydantic `2.14.3`, Pytest `9.2.0`.
- **Database:** PostgreSQL `17.4` (local Windows cluster in `backend/.pgdata/` on port `5433`; Docker Compose also provided).

## 5. Database Setup
Start the local PostgreSQL 17 cluster (Windows PowerShell):
```powershell
& "C:\Program Files\PostgreSQL\17\bin\postgres.exe" -D "D:\DBMS_Project\backend\.pgdata"
```
Ensure databases `seatlock_dev` and `seatlock_test` exist on `127.0.0.1:5433`.

*(Optional Docker alternative: `cd backend; docker compose up --build` if Docker Desktop is installed.)*

## 6. Environment Variables
Copy `backend/.env.example` to `backend/.env` and fill in your PostgreSQL credentials:
- `ENVIRONMENT=development`
- `POSTGRES_SERVER=127.0.0.1`
- `POSTGRES_PORT=5433`
- `POSTGRES_USER=<POSTGRES_USER>`
- `POSTGRES_PASSWORD=<POSTGRES_PASSWORD>`
- `POSTGRES_DB=seatlock_dev`
- `DATABASE_URL=postgresql+psycopg://<POSTGRES_USER>:<POSTGRES_PASSWORD>@127.0.0.1:5433/seatlock_dev`
- `TEST_DATABASE_URL=postgresql+psycopg://<POSTGRES_USER>:<POSTGRES_PASSWORD>@127.0.0.1:5433/seatlock_test`
- `ENABLE_BACKGROUND_WORKERS=true` (runs background expiry/outbox loops every 5s inside FastAPI lifespan; guarded off during `pytest`)

Frontend (`frontend/.env`):
- `VITE_USE_MOCK_DATA=false`
- `VITE_API_BASE_URL=/api/v1`

## 7. Migration Instructions
```powershell
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\alembic.exe" upgrade head
```

## 8. Seed Instructions
```powershell
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\python.exe" scripts\seed.py
```

## 9. Backend Execution
```powershell
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000 --reload
```
Optional standalone workers (single batch or continuous loop):
```powershell
& "D:\DBMS_Project\backend\.venv\Scripts\python.exe" -m app.workers.expiry_worker --once
& "D:\DBMS_Project\backend\.venv\Scripts\python.exe" -m app.workers.outbox_worker --once
```

## 10. Frontend Execution
```powershell
cd D:\DBMS_Project\frontend
npm install
npm run dev -- --host 0.0.0.0
```
Open `http://localhost:5173`. Note: default seeded travel date is `2026-11-10` (Trains `12951` and `12953`).

## 11. Test Execution
Run all 47 backend tests (auth/RBAC, models, constraints, APIs, payment simulator, workers, operations, concurrency lab, 50-thread concurrency, synchronized races) against `seatlock_test`:
```powershell
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\pytest.exe" -v
```
Run frontend TypeScript check and production build:
```powershell
cd D:\DBMS_Project\frontend
npm run build
```
Run database invariant verification script against `seatlock_dev`:
```powershell
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\python.exe" scripts\verify_invariants.py
```

## 12. SQL Script Execution
Standalone SQL scripts in [`sql/`](sql/) can be executed directly against PostgreSQL using `psql`:
```powershell
psql -h 127.0.0.1 -p 5433 -U <POSTGRES_USER> -d <target_db> -v ON_ERROR_STOP=1 -f sql\01_schema.sql
psql -h 127.0.0.1 -p 5433 -U <POSTGRES_USER> -d <target_db> -v ON_ERROR_STOP=1 -f sql\02_seed.sql
psql -h 127.0.0.1 -p 5433 -U <POSTGRES_USER> -d <target_db> -v ON_ERROR_STOP=1 -e -f sql\03_queries.sql
```
Captured output from an actual `psql` execution is archived in [`sql/sample_outputs.txt`](sql/sample_outputs.txt).

## 13. Benchmark Reproduction
```powershell
cd D:\DBMS_Project
& "D:\DBMS_Project\backend\.venv\Scripts\python.exe" benchmarks\run_benchmark.py
& "D:\DBMS_Project\backend\.venv\Scripts\python.exe" benchmarks\analyze_results.py
```
Outputs are written to `benchmarks/results/` (`raw_trials.csv`, `summary.csv`, `summary.json`), `benchmarks/charts/*.svg`, and [`docs/benchmark_report.md`](docs/benchmark_report.md).

## 14. Known Limitations
- **On-Read Expiry:** `GET /api/v1/trips/{id}/seats` reads current `trip_seats` without mutating expired holds; abandoned holds are transitioned automatically every 5s by the background expiry worker or lazily upon hold/confirm.
- **Ticket Receipt Printing:** Confirmation receipt supports browser print/save (`window.print()`); server-side PDF rendering is omitted to stay within scope.
- **No External Brokers:** Outbox events dispatch locally via `app.workers.outbox_worker` structured logging; no Kafka/Redis/payment gateway is used.
