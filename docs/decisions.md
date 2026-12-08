# SeatLock Explicit Engineering Decisions (PRD Appendix C)

This document records the explicit policy and engineering decisions required by PRD Appendix C.

1. **Authoritative Inventory Representation:**  
   `trip_seats.status` (`AVAILABLE`, `HELD`, `BOOKED`, `DISABLED`) is the authoritative fast inventory lock target, kept strictly synchronized within the **same ACID transaction** as `reservations.status` (`HELD`, `CONFIRMED`, `EXPIRED`, `CANCELLED`). Enforced by composite FK `fk_reservations_trip_seat_inventory`, partial unique index `uq_active_trip_seat`, and verified via `backend/scripts/verify_invariants.py`.

2. **Idempotency-Key Uniqueness Scope:**  
   Scoped per `(user_id, idempotency_key)` via unique constraint `uq_user_idempotency_key` on `idempotency_records`, combined with a transaction-scoped advisory lock `pg_advisory_xact_lock(hashtextextended(user_id:key, 0))`. Identical payload returns the cached response (`201`); different payload under the same key returns HTTP `422 Unprocessable Content`.

3. **Hold Duration:**  
   Fixed **10 minutes** (`timedelta(minutes=10)`) computed using PostgreSQL `clock_timestamp()`.

4. **Payment Failure Behaviour:**  
   Simulated payment failure records a `FAILED` row in `payment_attempts` and a `PAYMENT_FAILED` `outbox_events` entry, returns HTTP `402 Payment Required`, and **leaves the reservation `HELD`** so the customer can retry payment while the hold window remains valid.

5. **Cancellation Policy:**  
   `HELD` reservations can be explicitly released via `DELETE /api/v1/reservations/{id}` or `POST /api/v1/reservations/{id}/cancel` (`CANCELLED` + `AVAILABLE`). **`CONFIRMED` reservations cannot be cancelled** through the hold-release API (returns HTTP `400 Bad Request`, `CONFIRMED_RESERVATION_CANNOT_BE_RELEASED`), preserving committed ticketing finality in the initial release.

6. **Late Payment Behaviour:**  
   If `POST /api/v1/reservations/{id}/confirm` arrives after `hold_expiration_timestamp < clock_timestamp()`, confirmation **never resurrects** the hold. It atomically transitions `reservations.status` to `EXPIRED`, resets `trip_seats.status` to `AVAILABLE`, records `PaymentAttempt(status='REJECTED_EXPIRED')`, commits, and returns **HTTP `410 Gone`** (`HOLD_EXPIRED`).

7. **Default Isolation Level:**  
   PostgreSQL **`READ COMMITTED`** for production/default execution, paired with explicit `SELECT ... FOR UPDATE` row locks. (`SERIALIZABLE` was implemented separately in `benchmarks/strategies.py` for comparative evaluation.)

8. **Locking Strategy & Deadlock Prevention:**  
   Pessimistic row locking (`SELECT ... FOR UPDATE`) in canonical order: **`trip_seats` row first, then `reservations` row**, backed by `uq_active_trip_seat` partial unique index. Background workers use `FOR UPDATE SKIP LOCKED` to avoid blocking foreground checkouts.

9. **Bounded Retry Policy:**  
   Used in the `SERIALIZABLE` benchmark strategy: up to **5 retries** with exponential backoff (`0.004s * 2^attempt`, capped at `0.08s`) plus random jitter (`1–8ms`) exclusively on `SQLSTATE 40001` (`SerializationFailure`) / `40P01`. On the client side, the frontend reuses the same `Idempotency-Key` in `sessionStorage` across transient network/5xx retries.

10. **Outbox Semantics & Deferred Functionality:**  
    - Outbox delivery (`app/workers/outbox_worker.py`) provides **at-least-once** local structured-log dispatch with `retry_count` tracking (`max_retries=5`) and nested savepoints.
    - **Deferred (Out of Academic Scope):** JWT/OAuth user authentication, real payment gateway integration, PDF ticket generation, Kafka/Redis infrastructure, and full Operations / Concurrency Lab frontend dashboards.
