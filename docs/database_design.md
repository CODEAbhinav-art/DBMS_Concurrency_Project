# SeatLock Relational Database Design & Normalization

## 1. Entity-Relationship Diagram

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
    TRIP_SEATS ||--o{ RESERVATIONS : enforces_inventory_fk
    RESERVATIONS ||--o{ PAYMENT_ATTEMPTS : records
    RESERVATIONS ||--o{ IDEMPOTENCY_RECORDS : produces

    USERS {
        uuid id PK
        string full_name
        string email UK
        string phone_number
        timestamptz created_at
        timestamptz updated_at
    }
    TRIPS {
        uuid id PK
        string train_number
        string train_name
        string origin_station_code
        string destination_station_code
        timestamptz departure_timestamp
        timestamptz arrival_timestamp
        date travel_date
        numeric base_fare
        string currency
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
    }
    SEATS {
        uuid id PK
        uuid coach_id FK
        string seat_number
        int row_number
        string column_code
        string berth_classification
    }
    TRIP_SEATS {
        uuid id PK
        uuid trip_id FK
        uuid seat_id FK
        string status
        numeric fare_surcharge
        timestamptz held_expires_at
        int version
    }
    RESERVATIONS {
        uuid id PK
        string reservation_reference UK
        uuid user_id FK
        uuid trip_id FK
        uuid seat_id FK
        string status
        timestamptz hold_expiration_timestamp
        timestamptz confirmation_timestamp
        timestamptz cancellation_timestamp
        numeric base_fare
        numeric seat_surcharge
        numeric reservation_fee
        numeric service_charge
        numeric total_amount
        string currency
    }
    PAYMENT_ATTEMPTS {
        uuid id PK
        uuid reservation_id FK
        numeric amount
        string currency
        string payment_method
        string status
        string provider_reference UK
        string failure_reason
        timestamptz created_at
    }
    IDEMPOTENCY_RECORDS {
        uuid id PK
        uuid user_id FK
        string idempotency_key
        string request_hash
        string processing_status
        jsonb stored_response
        uuid reservation_id FK
    }
    OUTBOX_EVENTS {
        uuid id PK
        string event_type
        string aggregate_id
        jsonb payload
        string processing_status
        int retry_count
        timestamptz created_at
        timestamptz processed_at
    }
```

## 2. Relational Schema & Key Summary (9 Tables)

| Table | Primary Key | Foreign Keys | Key Constraints & Indexes |
|---|---|---|---|
| `users` | `id` (`UUID`) | — | `ix_users_email` (`UNIQUE`) |
| `trips` | `id` (`UUID`) | — | `ix_trips_origin_dest_date (origin_station_code, destination_station_code, travel_date)` |
| `coaches` | `id` (`UUID`) | `trip_id -> trips.id (CASCADE)` | `uq_trip_coach (trip_id, coach_code)`, positive capacity/row/col checks |
| `seats` | `id` (`UUID`) | `coach_id -> coaches.id (CASCADE)` | `uq_coach_seat_number (coach_id, seat_number)`, `ck_seat_berth_classification` |
| `trip_seats` | `id` (`UUID`) | `trip_id -> trips.id (CASCADE)`, `seat_id -> seats.id (CASCADE)` | `uq_trip_seat_inventory (trip_id, seat_id)`, `ck_trip_seat_status`, `ix_trip_seats_status_lookup` |
| `reservations` | `id` (`UUID`) | `user_id -> users.id (RESTRICT)`, `trip_id -> trips.id`, `seat_id -> seats.id`, `(trip_id, seat_id) -> trip_seats(trip_id, seat_id) (RESTRICT)` | `ix_reservations_reservation_reference` (`UNIQUE`), `ck_reservation_status`, **Partial Unique Index `uq_active_trip_seat`** |
| `payment_attempts` | `id` (`UUID`) | `reservation_id -> reservations.id (RESTRICT)` | `ix_payment_attempts_provider_reference` (`UNIQUE`), `ck_payment_attempt_status` |
| `idempotency_records` | `id` (`UUID`) | `user_id -> users.id (CASCADE)`, `reservation_id -> reservations.id (SET NULL)` | `uq_user_idempotency_key (user_id, idempotency_key)`, `ck_idempotency_processing_status` |
| `outbox_events` | `id` (`UUID`) | — | `ck_outbox_processing_status`, `ix_outbox_pending_events (processing_status, created_at)` |

## 3. Cardinalities
- `users (1) : (0..N) reservations` and `users (1) : (0..N) idempotency_records`
- `trips (1) : (1..N) coaches` and `coaches (1) : (1..N) seats`
- `trips (1) : (1..N) trip_seats` and `seats (1) : (1..N) trip_seats`
- `trip_seats (1) : (0..N) reservations` (historically many `EXPIRED`/`CANCELLED`, at most `1` active `HELD`/`CONFIRMED`)
- `reservations (1) : (0..N) payment_attempts`

## 4. Functional Dependencies
- `users`: `id -> {full_name, email, phone_number, created_at, updated_at}`; `email -> id`
- `trips`: `id -> {train_number, train_name, origin_station_code, destination_station_code, departure_timestamp, arrival_timestamp, travel_date, base_fare, currency}`
- `coaches`: `id -> {trip_id, coach_code, travel_class, capacity, rows, columns_per_row, layout_pattern}`; `(trip_id, coach_code) -> id`
- `seats`: `id -> {coach_id, seat_number, row_number, column_code, berth_classification}`; `(coach_id, seat_number) -> id`
- `trip_seats`: `id -> {trip_id, seat_id, status, fare_surcharge, held_expires_at, version}`; `(trip_id, seat_id) -> {id, status, fare_surcharge, held_expires_at, version}`
- `reservations`: `id -> {reservation_reference, user_id, trip_id, seat_id, status, hold_expiration_timestamp, confirmation_timestamp, cancellation_timestamp, base_fare, seat_surcharge, reservation_fee, service_charge, total_amount, currency}`; `reservation_reference -> id`
- `payment_attempts`: `id -> {reservation_id, amount, currency, payment_method, status, provider_reference, failure_reason, created_at}`

## 5. Normalization Justification (1NF, 2NF, 3NF)
- **First Normal Form (1NF):** Every column holds atomic scalar values (or opaque JSONB event/response snapshots in `outbox_events`/`idempotency_records` with no repeating column groups). Seat numbers (`1A`..`8F`) are separated into individual rows in `seats`, not comma-separated arrays.
- **Second Normal Form (2NF):** Every table has a single-column UUID surrogate primary key (`id`), so no partial key dependencies exist on composite keys; furthermore, on candidate composite keys (`(trip_id, seat_id)` in `trip_seats`, `(coach_id, seat_number)` in `seats`, `(user_id, idempotency_key)` in `idempotency_records`), all non-key attributes depend on the *entire* composite key (e.g., `status` and `fare_surcharge` depend on both `trip_id` and `seat_id`).
- **Third Normal Form (3NF):** Non-key attributes depend only on the primary key, not transitively on other non-key attributes:
  - Trip schedule attributes (`train_name`, `origin_station_code`, `base_fare`) live only in `trips`, not repeated in `coaches`, `seats`, or `trip_seats`.
  - Coach layout (`travel_class`, `layout_pattern`) lives only in `coaches`, not duplicated per seat in `seats`.
  - Customer profile (`full_name`, `email`) lives only in `users`, referenced by `user_id` FK.
  - **Intentional Financial Snapshot in `reservations`:** `base_fare`, `seat_surcharge`, `reservation_fee`, `service_charge`, and `total_amount` are purposefully snapshotted at booking time so later tariff changes on `trips` never retroactively rewrite past customer receipts.
