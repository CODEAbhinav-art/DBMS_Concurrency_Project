# SeatLock — Route-Based Railway Reservation & Segment Allocation Platform

**Team:** Abhinav Mishra (`24AI004`) & Aman Sharma (`24AI010`)  
**Course:** Database Management Systems (DBMS) Project  

---

## 1. Project Overview

SeatLock is a concurrency-safe, route-based railway reservation system inspired by **IRCTC**, backed by **PostgreSQL 17.4** (`btree_gist`). Instead of storing static trip copies for every station pair or locking an entire seat globally for the whole journey, SeatLock models ordered train routes, dated train runs, multi-passenger PNRs, and **half-open segment intervals `[from_stop_sequence, to_stop_sequence)`** so multiple passengers can legally share the same physical berth on non-overlapping legs while overlapping segments are strictly rejected at both the transaction and database constraint levels.

---

## 2. Core Features

- **Dynamic Station-to-Station Search:** Search any valid `(from, to, journey_date)` pair across ordered `train_run_stops`, including overnight trains filtered by boarding timestamp in `Asia/Kolkata`.
- **Complete Route & Stop Inspector:** Inspect every intermediate station with arrival/departure IST times, Day 1/Day 2 indicators, and cumulative distance (`km`).
- **Segment-Level Seat Availability (`[from, to)`):** Evaluates `existing.from_stop_sequence < requested.to_stop_sequence AND requested.from_stop_sequence < existing.to_stop_sequence` dynamically across `1A`, `2A`, `3A`, `SL`, `CC`, and `2S`.
- **PostgreSQL `btree_gist` Overlap Protection:** `excl_seat_allocation_no_overlap` GiST exclusion constraint + 5 composite foreign keys on `seat_allocations`, paired with deterministic `run_seat_id ASC` `SELECT ... FOR UPDATE` row locking.
- **Multi-Passenger Atomic PNR Bookings:** Supports 1–6 passengers with manual seat selection or automatic berth-preference assignment (all-or-nothing rollback), backend distance-based fare calculation (`fare_rules`), 10-minute holds, and `Idempotency-Key` replay.
- **Payment Simulator, Expiry & Cancellation:** Simulated `SUCCESS`/`FAILURE` outcomes (`402` preserves hold, `410` prevents resurrecting expired holds), `FOR UPDATE SKIP LOCKED` expiry & outbox workers, and whole-PNR cancellation releasing segment allocations cleanly.
- **Admin Management Panel (`ADMIN` role):** Dedicated sidebar interface to manage `stations`, `trains` & weekday `train_service_days`, ordered `train_routes` & `route_stops`, dated `train_runs` schedule generation/cancellation, `coaches` & `seats` (including dated `run_seats` maintenance), `fare_rules`, and global PNR `bookings`.
- **Authentication & RBAC:** PostgreSQL `scrypt` password hashes + SHA-256 `user_sessions` (`CUSTOMER`, `OPERATOR`, `ADMIN`).

---

## 3. Setup, Migration & Running

### Database & Environment
1. Start local PostgreSQL 17 cluster:
   ```powershell
   & "C:\Program Files\PostgreSQL\17\bin\postgres.exe" -D "D:\DBMS_Project\backend\.pgdata"
   ```
2. Configure `backend/.env` (copy `backend/.env.example`) and `frontend/.env` (`VITE_USE_MOCK_DATA=false`).

### Migrate & Seed
```powershell
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\alembic.exe" upgrade head
& "D:\DBMS_Project\backend\.venv\Scripts\python.exe" scripts\seed.py
```

### Run Backend & Frontend
```powershell
# Backend (FastAPI on :8000)
cd D:\DBMS_Project\backend
& "D:\DBMS_Project\backend\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000

# Frontend (Vite on :5173)
cd D:\DBMS_Project\frontend
npm run dev -- --host 0.0.0.0
```
Open `http://localhost:5173`. Default seeded travel dates include `2026-11-10`, `2026-11-11`, `2026-11-12` (e.g., `NDLS → RTM`, `RTM → MMCT`, `KOTA → BRC`) and current dates.

**Seeded Development Accounts:**
- Customer: `arjun@example.com` / `SeatLock@123` (or `priya.sharma@example.com`)
- Admin: `admin@seatlock.dev` / `Admin@123`
- Operator: `operator@seatlock.dev` / `Operator@123`

---

## 4. Verification Commands

- **Backend PostgreSQL Tests:** `cd D:\DBMS_Project\backend; & "D:\DBMS_Project\backend\.venv\Scripts\pytest.exe" -v`
- **Frontend Type-Check & Build:** `cd D:\DBMS_Project\frontend; npm run build`
- **Database Invariant Check:** `cd D:\DBMS_Project\backend; & "D:\DBMS_Project\backend\.venv\Scripts\python.exe" scripts\verify_invariants.py`
- **Standalone SQL Scripts:** Execute [`sql/01_schema.sql`](sql/01_schema.sql), [`sql/02_seed.sql`](sql/02_seed.sql), and [`sql/03_queries.sql`](sql/03_queries.sql) via `psql` (sample output in [`sql/sample_outputs.txt`](sql/sample_outputs.txt)).
- **Comparative Benchmarks:** `cd D:\DBMS_Project; & "D:\DBMS_Project\backend\.venv\Scripts\python.exe" benchmarks\run_benchmark.py; & "D:\DBMS_Project\backend\.venv\Scripts\python.exe" benchmarks\analyze_results.py`

---

## 5. Architecture & Documentation

- [`docs/architecture.md`](docs/architecture.md)
- [`docs/database_design.md`](docs/database_design.md)
- [`docs/booking_lifecycle.md`](docs/booking_lifecycle.md)
- [`docs/decisions.md`](docs/decisions.md)
- [`docs/PROJECT_HANDOFF.md`](docs/PROJECT_HANDOFF.md)
- [`docs/benchmark_report.md`](docs/benchmark_report.md)
