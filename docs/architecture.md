# SeatLock Technical Architecture

## 1. System Architecture Overview

SeatLock is structured as a modular monolith backed by **PostgreSQL 17.4**, prioritizing database-enforced invariants, explicit transaction boundaries, and clear separation between HTTP routing, domain services, and background workers.

```mermaid
flowchart TB
    subgraph Client["React 19 + TypeScript Frontend (:5173)"]
        BP["BookingPage.tsx\n(Trip Search, Seat Grid, Hold Recovery)"]
        RP["ReservationsPage.tsx\n(Lookup, Confirm/Fail Pay, Cancel)"]
        API["src/api/\nclient.ts | trips.ts | reservations.ts"]
        BP --> API
        RP --> API
    end

    subgraph FastAPI["FastAPI Application (:8000, /api/v1)"]
        Health["GET /health"]
        TripsAPI["GET /trips, /trips/{id}, /coaches, /seats"]
        ResAPI["POST /reservations\nGET /reservations, /reservations/{id}\nPOST /reservations/{id}/confirm\nDELETE|POST /reservations/{id}[/cancel]"]
    end

    subgraph Services["Service Layer (app/services/)"]
        TripsSvc["trips_service.py"]
        ResSvc["reservation_service.py\n(Canonical Lock Order:\ntrip_seats -> reservations)"]
        PaySim["payment_simulator.py\n(SUCCESS / FAILURE / REJECTED_EXPIRED)"]
        IdempSvc["idempotency.py\n(SHA-256 + Advisory Lock)"]
        PriceSvc["pricing.py\n(Decimal Engine)"]
    end

    subgraph Workers["Background Workers (app/workers/)"]
        ExpW["expiry_worker.py\n(FOR UPDATE SKIP LOCKED)"]
        OutW["outbox_worker.py\n(Retry + Local Idempotent Sink)"]
    end

    subgraph PG["PostgreSQL 17.4 (:5433)"]
        T1["trips / coaches / seats"]
        T2["trip_seats (Inventory Lock Target)"]
        T3["reservations (uq_active_trip_seat + fk_reservations_trip_seat_inventory)"]
        T4["payment_attempts / idempotency_records / outbox_events"]
    end

    API -- "Vite /api proxy" --> FastAPI
    TripsAPI --> TripsSvc --> T1 & T2
    ResAPI --> ResSvc
    ResSvc --> IdempSvc --> T4
    ResSvc --> PriceSvc
    ResSvc --> PaySim --> T4
    ResSvc --> T2 & T3 & T4
    ExpW --> T2 & T3 & T4
    OutW --> T4
```

## 2. Transaction & Locking Model

1. **Isolation Level (Default):** PostgreSQL `READ COMMITTED`.
2. **Canonical Lock Ordering:** Every mutating operation (`create_reservation_hold` lazy-expiry path, `confirm_reservation`, `cancel_reservation`, and `expiry_worker.expire_batch`) acquires row locks strictly in one order:
   - First: `trip_seats` row (`SELECT ... FOR UPDATE`)
   - Second: `reservations` row (`SELECT ... FOR UPDATE`)
   This eliminates cyclic wait graphs and prevents deadlocks.
3. **Database Guardrail:** `CREATE UNIQUE INDEX uq_active_trip_seat ON reservations (trip_id, seat_id) WHERE status IN ('HELD', 'CONFIRMED')` guarantees at the B-Tree index level that at most one active reservation can ever exist per `(trip_id, seat_id)`.
4. **Scoped Idempotency:** `create_reservation_hold` acquires a transaction-scoped advisory lock `pg_advisory_xact_lock(hashtextextended(user_id:key, 0))` to serialize absent-key races cleanly, then locks/validates `idempotency_records`.

## 3. Reservation Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> HELD : POST /reservations (Seat claimed + 10m timer)
    HELD --> CONFIRMED : POST /confirm + Payment SUCCESS (Inventory BOOKED)
    HELD --> HELD : POST /confirm + Payment FAILURE (HTTP 402, Attempt FAILED)
    HELD --> EXPIRED : Timer lapsed (expiry_worker or lazy expiry -> Inventory AVAILABLE)
    HELD --> CANCELLED : DELETE or POST /cancel (Inventory AVAILABLE)
    CONFIRMED --> CONFIRMED : Idempotent re-confirm returns booking
```

- `EXPIRED` and `CANCELLED` are terminal states.
- `CONFIRMED` bookings reject hold cancellation (`400 Bad Request`) and cannot be expired by any stale worker.
- Late payment arriving after `hold_expiration_timestamp` transitions the hold to `EXPIRED`, frees `trip_seats` to `AVAILABLE`, logs a `REJECTED_EXPIRED` `PaymentAttempt`, and returns `410 Gone`.
