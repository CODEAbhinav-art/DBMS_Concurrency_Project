# SeatLock Relational Database Architecture

## 1. Architectural Philosophy

SeatLock is not a standard CRUD application; it is an ACID-compliant reservation engine engineered to guarantee zero double-bookings, deterministic pricing, and safe concurrent access under heavy contention.

The schema is built upon three foundational database principles:
1. **Decoupling Physical Inventory from Customer Lifecycles:** The physical seat state (`trip_seats.status`) represents live capacity, while `reservations` maintains customer booking history, financial breakdowns, and expiration timers.
2. **Database-Enforced Invariants:** Concurrency safety cannot rely on application-level locks alone. PostgreSQL partial unique indexes, check constraints, foreign keys, and optimistic concurrency version tokens provide the final mathematical guarantee of correctness.
3. **Resilience Patterns:** Transactional Outbox for reliable domain event dispatching without distributed two-phase commits, and Idempotency Records for atomic deduplication of network retries.

---

## 2. Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    USERS ||--o{ RESERVATIONS : places
    USERS ||--o{ IDEMPOTENCY_RECORDS : initiates
    TRIPS ||--|{ COACHES : contains
    TRIPS ||--|{ TRIP_SEATS : schedules
    TRIPS ||--o{ RESERVATIONS : books
    COACHES ||--|{ SEATS : includes
    SEATS ||--|{ TRIP_SEATS : instantiates
    SEATS ||--o{ RESERVATIONS : allocated_in
    RESERVATIONS ||--o{ IDEMPOTENCY_RECORDS : produces

    USERS {
        uuid id PK
        string full_name
        string email UK
        string phone_number
        timestamp created_at
        timestamp updated_at
    }

    TRIPS {
        uuid id PK
        string train_number
        string train_name
        string origin_station_code
        string destination_station_code
        timestamp departure_timestamp
        timestamp arrival_timestamp
        date travel_date
        decimal base_fare
        string currency
        timestamp created_at
        timestamp updated_at
    }

    COACHES {
        uuid id PK
        uuid trip_id FK
        string coach_code
        string travel_class
        int capacity
        int rows
        int columns_per_row
        string layout_pattern
        timestamp created_at
    }

    SEATS {
        uuid id PK
        uuid coach_id FK
        string seat_number
        int row_number
        string column_code
        string berth_classification
        timestamp created_at
    }

    TRIP_SEATS {
        uuid id PK
        uuid trip_id FK
        uuid seat_id FK
        string status
        decimal fare_surcharge
        timestamp held_expires_at
        int version
        timestamp created_at
        timestamp updated_at
    }

    RESERVATIONS {
        uuid id PK
        string reservation_reference UK
        uuid user_id FK
        uuid trip_id FK
        uuid seat_id FK
        string status
        timestamp hold_expiration_timestamp
        timestamp confirmation_timestamp
        timestamp cancellation_timestamp
        decimal base_fare
        decimal seat_surcharge
        decimal reservation_fee
        decimal service_charge
        decimal total_amount
        string currency
        timestamp created_at
        timestamp updated_at
    }

    IDEMPOTENCY_RECORDS {
        uuid id PK
        uuid user_id FK
        string idempotency_key
        string request_hash
        string processing_status
        jsonb stored_response
        uuid reservation_id FK
        timestamp created_at
        timestamp updated_at
    }

    OUTBOX_EVENTS {
        uuid id PK
        string event_type
        string aggregate_id
        jsonb payload
        string processing_status
        int retry_count
        timestamp created_at
        timestamp processed_at
    }
```

---

## 3. Relational Schema Specification

### 3.1 `users`
Represents travelers and registered customers.
- `id` (UUID, Primary Key): Cryptographic identifier.
- `full_name` (VARCHAR(255), NOT NULL): Passenger legal name.
- `email` (VARCHAR(255), NOT NULL, Unique Index): Unique customer identifier.
- `phone_number` (VARCHAR(50), NULLABLE): Contact phone.
- `created_at` / `updated_at` (TIMESTAMPTZ, NOT NULL): Audit timestamps.

### 3.2 `trips`
Scheduled railway services operating between designated stations on specific dates.
- `id` (UUID, Primary Key): Unique trip identifier.
- `train_number` (VARCHAR(20), NOT NULL, Indexed): IRCTC/Service number (e.g. `12951`).
- `train_name` (VARCHAR(255), NOT NULL): e.g. "Mumbai Rajdhani Express".
- `origin_station_code` (VARCHAR(10), NOT NULL, Indexed): Departure station (`NDLS`).
- `destination_station_code` (VARCHAR(10), NOT NULL, Indexed): Arrival station (`MMCT`).
- `departure_timestamp` (TIMESTAMPTZ, NOT NULL): Scheduled departure in UTC.
- `arrival_timestamp` (TIMESTAMPTZ, NOT NULL): Scheduled arrival in UTC.
- `travel_date` (DATE, NOT NULL, Indexed): Operational departure calendar date.
- `base_fare` (NUMERIC(10, 2), NOT NULL): Base journey fare (e.g. ₹1,100.00).
- `currency` (VARCHAR(3), NOT NULL): Default `INR`.
- Composite Index: `(origin_station_code, destination_station_code, travel_date)` for high-throughput station search.

### 3.3 `coaches`
Physical railway carriage instances attached to a specific trip.
- `id` (UUID, Primary Key).
- `trip_id` (UUID, Foreign Key -> `trips.id` ON DELETE CASCADE).
- `coach_code` (VARCHAR(10), NOT NULL): e.g. `B1`, `B2`, `A1`.
- `travel_class` (VARCHAR(10), NOT NULL): `1A`, `2A`, `3A`, `SL`, `CC`, `EC`.
- `capacity` (INTEGER, NOT NULL, CHECK > 0): Total seats (e.g. 48 for 2A).
- `rows` (INTEGER, NOT NULL, CHECK > 0): Row count (8 for standard 2A).
- `columns_per_row` (INTEGER, NOT NULL, CHECK > 0): 6 columns (`A` through `F`).
- `layout_pattern` (VARCHAR(50), NOT NULL): `2-aisle-2-side-2`.
- Constraint: `uq_trip_coach UNIQUE (trip_id, coach_code)`.

### 3.4 `seats`
Static physical seat position definitions within a carriage fixture.
- `id` (UUID, Primary Key).
- `coach_id` (UUID, Foreign Key -> `coaches.id` ON DELETE CASCADE).
- `seat_number` (VARCHAR(10), NOT NULL): e.g. `1E`, `14C`.
- `row_number` (INTEGER, NOT NULL, CHECK > 0): 1 through 8.
- `column_code` (VARCHAR(5), NOT NULL): `A`, `B`, `C`, `D`, `E`, `F`.
- `berth_classification` (VARCHAR(20), NOT NULL):
  - `WINDOW`: Columns A, D (+₹50 modifier).
  - `AISLE`: Columns B, C (+₹0 modifier).
  - `SIDE_LOWER`: Column E (+₹50 modifier).
  - `SIDE_UPPER`: Column F (+₹0 modifier).
  - `MIDDLE`: 3A standard cabins (+₹0 modifier).
- Constraints:
  - `uq_coach_seat_number UNIQUE (coach_id, seat_number)`
  - `ck_seat_berth_classification CHECK (berth_classification IN ('WINDOW', 'MIDDLE', 'AISLE', 'SIDE_LOWER', 'SIDE_UPPER'))`.

### 3.5 `trip_seats` (Authoritative Inventory)
Materialized inventory instance connecting a specific seat to a specific trip date.
- `id` (UUID, Primary Key).
- `trip_id` (UUID, Foreign Key -> `trips.id` ON DELETE CASCADE).
- `seat_id` (UUID, Foreign Key -> `seats.id` ON DELETE CASCADE).
- `status` (VARCHAR(20), NOT NULL, Default `AVAILABLE`):
  - `AVAILABLE`: Free to be selected or held.
  - `HELD`: Locked under an active, unexpired hold session.
  - `BOOKED`: Committed to a confirmed booking.
  - `DISABLED`: Taken out of service for crew or maintenance.
- `fare_surcharge` (NUMERIC(10, 2), NOT NULL, Default 0.00): Berth premium (e.g. ₹50.00).
- `held_expires_at` (TIMESTAMPTZ, NULLABLE): Expiration timestamp for holds.
- `version` (INTEGER, NOT NULL, Default 1): Optimistic lock version counter.
- Constraints:
  - `uq_trip_seat_inventory UNIQUE (trip_id, seat_id)`
  - `ck_trip_seat_status CHECK (status IN ('AVAILABLE', 'HELD', 'BOOKED', 'DISABLED'))`.

### 3.6 `reservations`
Customer booking lifecycle record preserving comprehensive audit trails.
- `id` (UUID, Primary Key).
- `reservation_reference` (VARCHAR(32), NOT NULL, Unique Index): Human-readable reference (`SL-2026-XXXX`).
- `user_id` (UUID, Foreign Key -> `users.id` ON DELETE RESTRICT).
- `trip_id` (UUID, Foreign Key -> `trips.id` ON DELETE RESTRICT).
- `seat_id` (UUID, Foreign Key -> `seats.id` ON DELETE RESTRICT).
- `status` (VARCHAR(20), NOT NULL, Default `HELD`):
  - `HELD`: Active 10-minute hold.
  - `CONFIRMED`: Paid and confirmed reservation.
  - `EXPIRED`: Hold window elapsed.
  - `CANCELLED`: Aborted or cancelled.
- Itemized Fare Breakdown:
  - `base_fare` (NUMERIC(10, 2)): Train base fare (e.g. ₹1,100.00).
  - `seat_surcharge` (NUMERIC(10, 2)): Berth modifier (+₹50 for 1E, +₹0 for 1B).
  - `reservation_fee` (NUMERIC(10, 2)): Fixed fee (₹50.00).
  - `service_charge` (NUMERIC(10, 2)): Fixed fee (₹100.00).
  - `total_amount` (NUMERIC(10, 2)): Exactly sum of base + surcharge + fees.
- Critical Constraints:
  - `uq_active_trip_seat UNIQUE (trip_id, seat_id) WHERE status IN ('HELD', 'CONFIRMED')`: Partial unique index guaranteeing zero double-allocations at the database engine level.
  - `fk_reservations_trip_seat_inventory FOREIGN KEY (trip_id, seat_id) REFERENCES trip_seats (trip_id, seat_id) ON DELETE RESTRICT`: Composite foreign key enforcing that every reservation references a valid, scheduled trip-seat inventory row. Added in Alembic migration `3d738e3df671`.

### 3.7 `idempotency_records`
Enforces atomic request deduplication across transient network retries.
- `id` (UUID, Primary Key).
- `user_id` (UUID, Foreign Key -> `users.id` ON DELETE CASCADE).
- `idempotency_key` (VARCHAR(255), NOT NULL): Client-generated UUID/key from header.
- `request_hash` (VARCHAR(64), NOT NULL): SHA-256 hash of the request body.
- `processing_status` (VARCHAR(20), NOT NULL): `STARTED`, `SUCCEEDED`, `FAILED`.
- `stored_response` (JSONB, NULLABLE): Cached response payload returned on retry.
- `reservation_id` (UUID, Foreign Key -> `reservations.id` ON DELETE SET NULL).
- Constraint: `uq_user_idempotency_key UNIQUE (user_id, idempotency_key)`.

### 3.8 `outbox_events`
Transactional Outbox table providing guaranteed at-least-once domain event dispatch.
- `id` (UUID, Primary Key).
- `event_type` (VARCHAR(100), NOT NULL): e.g. `RESERVATION_HELD`, `RESERVATION_CONFIRMED`.
- `aggregate_id` (VARCHAR(100), NOT NULL): Reservation reference or trip ID.
- `payload` (JSONB, NOT NULL): Full event data.
- `processing_status` (VARCHAR(20), NOT NULL): `PENDING`, `PROCESSING`, `PUBLISHED`, `FAILED`.
- `retry_count` (INTEGER, NOT NULL, Default 0).
- `created_at` (TIMESTAMPTZ, NOT NULL, Indexed).
- `processed_at` (TIMESTAMPTZ, NULLABLE).

### 3.9 `payment_attempts`
Durable audit trail for simulated payment attempts (`ffae96de4c67`).
- `id` (UUID, Primary Key).
- `reservation_id` (UUID, Foreign Key -> `reservations.id` ON DELETE CASCADE).
- `amount` (NUMERIC(10, 2), NOT NULL).
- `payment_method` (VARCHAR(20), NOT NULL).
- `outcome` (VARCHAR(20), NOT NULL): `SUCCEEDED`, `FAILED`, `REJECTED_EXPIRED`.
- `failure_reason` (VARCHAR(255), NULLABLE).
- `created_at` (TIMESTAMPTZ, NOT NULL).

### 3.10 `user_sessions` & User Auth Fields (`9ed2991b612e`)
- `users.password_hash` (`VARCHAR(255)`): salted `scrypt` credential digest.
- `users.role` (`VARCHAR(20)`, CHECK `role IN ('CUSTOMER', 'OPERATOR')`).
- `user_sessions`: `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE), `token_hash` (UNIQUE SHA-256 hex digest), `expires_at` (`TIMESTAMPTZ`), `revoked_at` (`TIMESTAMPTZ`), `created_at` (`TIMESTAMPTZ`).
