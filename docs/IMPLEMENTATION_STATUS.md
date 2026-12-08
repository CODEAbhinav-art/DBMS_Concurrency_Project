# SeatLock implementation status

Last updated: 2026-12-08

## Backend & Database — COMPLETE AND VERIFIED

- **Database:** PostgreSQL 17.4 running locally on port `5433` (`seatlock_dev` & `seatlock_test`) at Alembic head revision `9ed2991b612e` (`user_sessions`, `users.password_hash`, `users.role` added cleanly on top of `ffae96de4c67`, `3d738e3df671`, and `e8e26850d005`).
- **Authentication & RBAC:** `app/services/auth_service.py` + `app/api/deps.py` implement stdlib `scrypt` password hashing, DB-backed `user_sessions` (SHA-256 token hash), per-user reservation ownership enforcement (`401`/`403`), and `OPERATOR` RBAC on `/operations/*`.
- **Core Booking & Concurrency:** `SELECT ... FOR UPDATE` on `trip_seats` + canonical lock order (`trip_seats` -> `reservations`), PostgreSQL partial unique index `uq_active_trip_seat`, composite FK `fk_reservations_trip_seat_inventory`, and scoped idempotency (`pg_advisory_xact_lock` + SHA-256 + `idempotency_records`).
- **Payment Simulator:** `app/services/payment_simulator.py` records durable `payment_attempts` rows (`SUCCEEDED`, `FAILED`, `REJECTED_EXPIRED`). Failed payments return HTTP `402` and preserve the hold; late payments after expiry return HTTP `410`, expire the hold, and never resurrect it.
- **Background Workers:** `app/workers/expiry_worker.py` and `app/workers/outbox_worker.py` use `FOR UPDATE SKIP LOCKED` in bounded batches, integrated via FastAPI lifespan (`ENABLE_BACKGROUND_WORKERS=true`, disabled automatically under `pytest`).
- **Operations & Concurrency Lab APIs:** `GET /api/v1/operations/overview`, `POST /api/v1/operations/workers/expire`, `POST /api/v1/operations/workers/outbox`, `PATCH /api/v1/operations/seats/{trip_id}/{seat_id}/status`, and `POST /api/v1/concurrency/simulate`.
- **Verification:** `pytest -v` against `seatlock_test` -> **47 passed**, including auth/RBAC, 50-thread hot-seat contention, 10-thread idempotency storms, and synchronized expiry/confirm & confirm/cancel races. `scripts/verify_invariants.py` confirms `0` invariant violations on `seatlock_dev`.

## Frontend — COMPLETE AND VERIFIED

- **Authentication Modal & Session Recovery:** Sign in / Register modal (`AuthModal.tsx`), `AuthContext.tsx` Bearer session persistence across reloads, one-click seeded dev account fill helpers (`arjun@example.com`, `operator@seatlock.dev`), and automatic `401` handling.
- **Book a seat:** Live PostgreSQL trip search, 48-seat/24-seat coach maps, deterministic fare calculation, 10m hold countdown, `localStorage` refresh recovery, `sessionStorage`-backed `Idempotency-Key` retries, payment simulator controls, and receipt printing/navigation.
- **My reservations:** Isolated to the authenticated user (`OPERATOR` sees platform-wide reservations), filter by status, lookup by reference (`SL-...`), view payment attempts, and confirm/simulate-failure/release holds directly.
- **Operations:** Gated to `OPERATOR` accounts; live PostgreSQL invariant checks, inventory/reservation/payment/outbox counts, hold queue, manual worker triggers, and seat maintenance toggle (`DISABLED` / `AVAILABLE`).
- **Concurrency lab:** Live multi-threaded PostgreSQL contention experiments (`hot_seat`, `idempotency_storm`, and 3-strategy comparison) with latency distributions and invariant proof.
- **Verification:** `npm run build` (`tsc && vite build`) passed cleanly; headless Edge CDP E2E (`frontend/verify-live-e2e.mjs`) passed across auth, RBAC, and all 4 tabs with live backend + PostgreSQL.

## Comparative Benchmarks & SQL Scripts — COMPLETE AND VERIFIED

- **Benchmarks (`benchmarks/`):** Executed 36 trials (`select_for_update`, `conditional_update`, `serializable` x 4 scenarios x 3 trials) against `seatlock_test` with `0` duplicate active reservations and `0` inventory inconsistencies; raw CSV/JSON and SVG charts generated in `benchmarks/results/` and `benchmarks/charts/`.
- **SQL (`sql/`):** `01_schema.sql`, `02_seed.sql`, and `03_queries.sql` verified via `psql` on a clean database with real captured output in `sql/sample_outputs.txt`.

## Deferred / On Hold Until User Requests

- Final faculty PDF report (8–10 pages), presentation slides (8–10 slides), and submission ZIP (`24AI004_24AI010.zip`) — intentionally held until explicitly requested.
