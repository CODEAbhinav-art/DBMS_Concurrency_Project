# SeatLock — Database Design & Entity-Relationship Specification

Target DBMS: **PostgreSQL 17.4** (`pgcrypto` + `btree_gist` extensions)  
Authoritative Migrations: `e8e26850d005` → `3d738e3df671` → `ffae96de4c67` → `9ed2991b612e` → `4e21f5e477fd` → `941cd4f2f500`  
Standalone DDL Script: [`sql/01_schema.sql`](../sql/01_schema.sql)

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    STATIONS ||--o{ ROUTE_STOPS : "referenced by"
    STATIONS ||--o{ TRAIN_RUN_STOPS : "snapshot stop"
    TRAINS ||--o{ TRAIN_ROUTES : "has routes"
    TRAINS ||--o{ TRAIN_SERVICE_DAYS : "operates on"
    TRAINS ||--o{ COACHES : "consists of"
    TRAIN_ROUTES ||--o{ ROUTE_STOPS : "ordered stops"
    TRAIN_ROUTES ||--o{ TRAIN_RUNS : "instantiates"
    TRAIN_RUNS ||--o{ TRAIN_RUN_STOPS : "dated timetable"
    TRAIN_RUNS ||--o{ RUN_SEATS : "materializes seats"
    TRAIN_RUNS ||--o{ BOOKINGS : "booked for"
    COACH_CLASSES ||--o{ COACHES : "classifies"
    COACH_CLASSES ||--o{ FARE_RULES : "priced by"
    COACH_CLASSES ||--o{ BOOKINGS : "booked class"
    COACHES ||--o{ SEATS : "contains"
    SEATS ||--o{ RUN_SEATS : "mapped per run"
    USERS ||--o{ USER_SESSIONS : "authenticates"
    USERS ||--o{ BOOKINGS : "owns PNR"
    USERS ||--o{ IDEMPOTENCY_RECORDS : "scoped keys"
    BOOKINGS ||--o{ BOOKING_PASSENGERS : "lists"
    BOOKINGS ||--o{ SEAT_ALLOCATIONS : "segment locks"
    BOOKING_PASSENGERS ||--o| SEAT_ALLOCATIONS : "assigned seat"
    RUN_SEATS ||--o{ SEAT_ALLOCATIONS : "occupied segments"
    BOOKINGS ||--o{ PAYMENT_ATTEMPTS : "payment history"
    BOOKINGS ||--o{ IDEMPOTENCY_RECORDS : "cached reply"
```

---

## 2. Core Route-Based Tables

### A. Railway Master Data

| Table | Primary Key | Key Columns & Constraints |
|---|---|---|
| `stations` | `station_id (UUID)` | `station_code (UNIQUE)`, `station_name`, `city`, `state`, `is_active` |
| `trains` | `train_id (UUID)` | `train_number (UNIQUE)`, `train_name`, `train_type`, `is_active` |
| `train_routes` | `route_id (UUID)` | `train_id (FK -> trains)`, `route_code`, `effective_from`, `effective_until`, `UNIQUE (train_id, route_code)`, `CHECK (effective_until IS NULL OR effective_until >= effective_from)` |
| `route_stops` | `route_stop_id (UUID)` | `route_id (FK)`, `station_id (FK)`, `stop_sequence`, `arrival_time`, `departure_time`, `arrival_day_offset`, `departure_day_offset`, `distance_from_origin`; `UNIQUE (route_id, stop_sequence)`, `UNIQUE (route_id, station_id)`, `CHECK (stop_sequence >= 1 AND distance_from_origin >= 0)` |

### B. Scheduling & Dated Train Runs

| Table | Primary Key | Key Columns & Constraints |
|---|---|---|
| `train_service_days` | `(train_id, day_of_week)` | `train_id (FK -> trains)`, `day_of_week (0..6)` |
| `train_runs` | `train_run_id (UUID)` | `route_id (FK -> train_routes)`, `service_date`, `status ('SCHEDULED','ACTIVE','COMPLETED','CANCELLED')`, `UNIQUE (route_id, service_date)` |
| `train_run_stops` | `run_stop_id (UUID)` | `train_run_id (FK)`, `station_id (FK)`, `stop_sequence`, `arrival_at (TIMESTAMPTZ)`, `departure_at (TIMESTAMPTZ)`, `distance_from_origin`; `UNIQUE (train_run_id, stop_sequence)` (`uq_run_stop_seq`), `UNIQUE (train_run_id, station_id)` |

### C. Coaches, Classes, Fare Rules & Physical Seats

| Table | Primary Key | Key Columns & Constraints |
|---|---|---|
| `coach_classes` | `class_id (UUID)` | `class_code (UNIQUE: 1A,2A,3A,SL,CC,2S)`, `class_name`, `sort_order` |
| `fare_rules` | `fare_rule_id (UUID)` | `class_id (FK)`, `base_fare`, `fare_per_km`, `reservation_charge`, `service_charge`, `effective_from`, `effective_until`, `UNIQUE (class_id, effective_from)` |
| `coaches` | `id (UUID)` | `train_id (FK -> trains, nullable for legacy trips)`, `class_id (FK)`, `coach_position`, `coach_code`, `travel_class`, `capacity`, `rows`, `columns_per_row`, `layout_pattern`; partial unique indexes `uq_train_coach_code` and `uq_train_coach_position` |
| `seats` | `id (UUID)` | `coach_id (FK -> coaches)`, `seat_number`, `row_number`, `column_code`, `berth_classification`, `berth_type`, `position`; `UNIQUE (coach_id, seat_number)` |
| `run_seats` | `run_seat_id (UUID)` | `train_run_id (FK -> train_runs)`, `seat_id (FK -> seats)`, `is_enabled`; `UNIQUE (train_run_id, seat_id)`, `UNIQUE (run_seat_id, train_run_id)` |

### D. PNR Bookings & Segment-Level Allocations

| Table | Primary Key | Key Columns & Composite Foreign Keys |
|---|---|---|
| `bookings` | `booking_id (UUID)` | `pnr (UNIQUE)`, `user_id (FK)`, `train_run_id (FK)`, `class_id (FK)`, `from_stop_sequence`, `to_stop_sequence`, `booking_status ('HELD','CONFIRMED','EXPIRED','CANCELLED')`, `hold_expires_at`, `confirmed_at`, `cancelled_at`, immutable fare snapshot (`distance_km`, `base_fare`, `distance_charge`, `reservation_charge`, `service_charge`, `per_passenger_fare`, `passenger_count`, `total_amount`); `fk_bookings_from_stop`, `fk_bookings_to_stop`, `UNIQUE (booking_id, train_run_id, from_stop_sequence, to_stop_sequence)` |
| `booking_passengers` | `passenger_id (UUID)` | `booking_id (FK -> bookings)`, `passenger_number`, `passenger_name`, `age (1..120)`, `gender`, `berth_preference`; `UNIQUE (booking_id, passenger_number)`, `UNIQUE (passenger_id, booking_id)` |
| `seat_allocations` | `allocation_id (UUID)` | `booking_id`, `passenger_id`, `train_run_id`, `run_seat_id`, `from_stop_sequence`, `to_stop_sequence`, `status ('HELD','CONFIRMED','EXPIRED','CANCELLED')`, `expires_at`; composite FKs `fk_alloc_passenger_booking`, `fk_alloc_booking_segment`, `fk_alloc_run_seat`, `fk_alloc_from_stop`, `fk_alloc_to_stop`; **`excl_seat_allocation_no_overlap` GiST partial exclusion constraint** |

### E. Auth, Payments, Idempotency & Outbox

- `users`, `user_sessions` (SHA-256 `token_hash` bearer sessions)
- `payment_attempts` (nullable `reservation_id`, nullable `booking_id`, `ck_payment_attempt_parent`)
- `idempotency_records` (`UNIQUE (user_id, idempotency_key)`, SHA-256 `request_hash`, JSONB `stored_response`, `booking_id`)
- `outbox_events` (`BOOKING_HELD`, `BOOKING_CONFIRMED`, `BOOKING_EXPIRED`, `BOOKING_CANCELLED`)

### F. Legacy Tables Preserved Additively

`trips`, `trip_seats`, and `reservations` remain intact (non-destructively preserved per safe migration policy) while new traffic uses `train_runs`, `run_seats`, `bookings`, and `seat_allocations`.

---

## 3. Normalization Notes

- Core master, schedule, run, passenger, and allocation tables satisfy **3NF / BCNF**: every non-key attribute depends solely on the full primary/candidate key with no transitive dependencies.
- Controlled intentional denormalizations:
  - `bookings` snapshots fare components (`base_fare`, `distance_charge`, `reservation_charge`, `service_charge`, `per_passenger_fare`, `total_amount`) so later `fare_rules` updates never mutate historical receipts.
  - `seat_allocations` replicates `(train_run_id, from_stop_sequence, to_stop_sequence)` from `bookings` (protected by composite FK `fk_alloc_booking_segment`) so PostgreSQL can evaluate `excl_seat_allocation_no_overlap` using a single-table GiST index without triggers.
