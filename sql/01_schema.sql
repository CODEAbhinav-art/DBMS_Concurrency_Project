-- =============================================================================
-- SeatLock — PostgreSQL Relational Schema DDL (01_schema.sql)
-- Concurrency-Safe Railway Seat Allocation and Reservation Management System
-- Target DBMS: PostgreSQL 17.4
-- Matches Alembic revisions e8e26850d005, 3d738e3df671, and ffae96de4c67
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Users table: customer and operator identity records with scrypt password hashes
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    phone_number VARCHAR(50),
    password_hash VARCHAR(255),
    role VARCHAR(20) NOT NULL DEFAULT 'CUSTOMER',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_user_role CHECK (role IN ('CUSTOMER', 'OPERATOR'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email);

-- 1b. User Sessions table: PostgreSQL-backed bearer authentication sessions
CREATE TABLE IF NOT EXISTS user_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    token_hash VARCHAR(64) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_user_sessions_token_hash ON user_sessions (token_hash);
CREATE INDEX IF NOT EXISTS ix_user_sessions_user_id ON user_sessions (user_id);

-- 2. Trips table: scheduled railway departures
CREATE TABLE IF NOT EXISTS trips (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    train_number VARCHAR(20) NOT NULL,
    train_name VARCHAR(255) NOT NULL,
    origin_station_code VARCHAR(10) NOT NULL,
    destination_station_code VARCHAR(10) NOT NULL,
    departure_timestamp TIMESTAMPTZ NOT NULL,
    arrival_timestamp TIMESTAMPTZ NOT NULL,
    travel_date DATE NOT NULL,
    base_fare NUMERIC(10, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_trips_train_number ON trips (train_number);
CREATE INDEX IF NOT EXISTS ix_trips_origin_station_code ON trips (origin_station_code);
CREATE INDEX IF NOT EXISTS ix_trips_destination_station_code ON trips (destination_station_code);
CREATE INDEX IF NOT EXISTS ix_trips_travel_date ON trips (travel_date);
CREATE INDEX IF NOT EXISTS ix_trips_origin_dest_date
    ON trips (origin_station_code, destination_station_code, travel_date);

-- 3. Coaches table: physical carriages attached to a trip
CREATE TABLE IF NOT EXISTS coaches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trip_id UUID NOT NULL REFERENCES trips (id) ON DELETE CASCADE,
    coach_code VARCHAR(10) NOT NULL,
    travel_class VARCHAR(10) NOT NULL,
    capacity INTEGER NOT NULL,
    rows INTEGER NOT NULL,
    columns_per_row INTEGER NOT NULL,
    layout_pattern VARCHAR(50) NOT NULL DEFAULT '2-aisle-2-side-2',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_trip_coach UNIQUE (trip_id, coach_code),
    CONSTRAINT ck_coach_capacity_positive CHECK (capacity > 0),
    CONSTRAINT ck_coach_rows_positive CHECK (rows > 0),
    CONSTRAINT ck_coach_columns_positive CHECK (columns_per_row > 0)
);
CREATE INDEX IF NOT EXISTS ix_coaches_trip_id ON coaches (trip_id);

-- 4. Seats table: physical berth definitions within a coach
CREATE TABLE IF NOT EXISTS seats (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    coach_id UUID NOT NULL REFERENCES coaches (id) ON DELETE CASCADE,
    seat_number VARCHAR(10) NOT NULL,
    row_number INTEGER NOT NULL,
    column_code VARCHAR(5) NOT NULL,
    berth_classification VARCHAR(20) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_coach_seat_number UNIQUE (coach_id, seat_number),
    CONSTRAINT ck_seat_berth_classification CHECK (
        berth_classification IN ('WINDOW', 'MIDDLE', 'AISLE', 'SIDE_LOWER', 'SIDE_UPPER')
    ),
    CONSTRAINT ck_seat_row_positive CHECK (row_number > 0)
);
CREATE INDEX IF NOT EXISTS ix_seats_coach_id ON seats (coach_id);

-- 5. Trip Seats table: authoritative per-trip seat availability & row-lock target
CREATE TABLE IF NOT EXISTS trip_seats (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trip_id UUID NOT NULL REFERENCES trips (id) ON DELETE CASCADE,
    seat_id UUID NOT NULL REFERENCES seats (id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE',
    fare_surcharge NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    held_expires_at TIMESTAMPTZ,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_trip_seat_inventory UNIQUE (trip_id, seat_id),
    CONSTRAINT ck_trip_seat_status CHECK (
        status IN ('AVAILABLE', 'HELD', 'BOOKED', 'DISABLED')
    )
);
CREATE INDEX IF NOT EXISTS ix_trip_seats_trip_id ON trip_seats (trip_id);
CREATE INDEX IF NOT EXISTS ix_trip_seats_seat_id ON trip_seats (seat_id);
CREATE INDEX IF NOT EXISTS ix_trip_seats_status_lookup ON trip_seats (trip_id, status);

-- 6. Reservations table: booking lifecycle & itemized fare ledger
CREATE TABLE IF NOT EXISTS reservations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reservation_reference VARCHAR(32) NOT NULL,
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    trip_id UUID NOT NULL REFERENCES trips (id) ON DELETE RESTRICT,
    seat_id UUID NOT NULL REFERENCES seats (id) ON DELETE RESTRICT,
    status VARCHAR(20) NOT NULL DEFAULT 'HELD',
    hold_expiration_timestamp TIMESTAMPTZ,
    confirmation_timestamp TIMESTAMPTZ,
    cancellation_timestamp TIMESTAMPTZ,
    base_fare NUMERIC(10, 2) NOT NULL,
    seat_surcharge NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    reservation_fee NUMERIC(10, 2) NOT NULL DEFAULT 50.00,
    service_charge NUMERIC(10, 2) NOT NULL DEFAULT 100.00,
    total_amount NUMERIC(10, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_reservations_trip_seat_inventory
        FOREIGN KEY (trip_id, seat_id)
        REFERENCES trip_seats (trip_id, seat_id)
        ON DELETE RESTRICT,
    CONSTRAINT ck_reservation_status CHECK (
        status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')
    )
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_reservations_reservation_reference
    ON reservations (reservation_reference);
CREATE INDEX IF NOT EXISTS ix_reservations_user_id ON reservations (user_id);
CREATE INDEX IF NOT EXISTS ix_reservations_trip_id ON reservations (trip_id);
CREATE INDEX IF NOT EXISTS ix_reservations_seat_id ON reservations (seat_id);

-- INVARIANT A: At most one active reservation (HELD or CONFIRMED) per (trip_id, seat_id)
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_trip_seat
    ON reservations (trip_id, seat_id)
    WHERE status IN ('HELD', 'CONFIRMED');

-- 7. Payment Attempts table: local payment simulator audit history
CREATE TABLE IF NOT EXISTS payment_attempts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reservation_id UUID NOT NULL REFERENCES reservations (id) ON DELETE RESTRICT,
    amount NUMERIC(10, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    payment_method VARCHAR(40) NOT NULL DEFAULT 'SIMULATED_CARD',
    status VARCHAR(24) NOT NULL,
    provider_reference VARCHAR(64) NOT NULL,
    failure_reason VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_payment_attempt_status CHECK (
        status IN ('SUCCEEDED', 'FAILED', 'REJECTED_EXPIRED')
    )
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_payment_attempts_provider_reference
    ON payment_attempts (provider_reference);
CREATE INDEX IF NOT EXISTS ix_payment_attempts_reservation_id
    ON payment_attempts (reservation_id);

-- 8. Idempotency Records table: scoped retry deduplication
CREATE TABLE IF NOT EXISTS idempotency_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    idempotency_key VARCHAR(255) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    processing_status VARCHAR(20) NOT NULL DEFAULT 'STARTED',
    stored_response JSONB,
    reservation_id UUID REFERENCES reservations (id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_idempotency_key UNIQUE (user_id, idempotency_key),
    CONSTRAINT ck_idempotency_processing_status CHECK (
        processing_status IN ('STARTED', 'SUCCEEDED', 'FAILED')
    )
);
CREATE INDEX IF NOT EXISTS ix_idempotency_records_user_id ON idempotency_records (user_id);

-- 9. Outbox Events table: transactional domain event queue
CREATE TABLE IF NOT EXISTS outbox_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type VARCHAR(100) NOT NULL,
    aggregate_id VARCHAR(100) NOT NULL,
    payload JSONB NOT NULL,
    processing_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    retry_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ,
    CONSTRAINT ck_outbox_processing_status CHECK (
        processing_status IN ('PENDING', 'PROCESSING', 'PUBLISHED', 'FAILED')
    )
);
CREATE INDEX IF NOT EXISTS ix_outbox_events_event_type ON outbox_events (event_type);
CREATE INDEX IF NOT EXISTS ix_outbox_events_aggregate_id ON outbox_events (aggregate_id);
CREATE INDEX IF NOT EXISTS ix_outbox_events_created_at ON outbox_events (created_at);
CREATE INDEX IF NOT EXISTS ix_outbox_pending_events
    ON outbox_events (processing_status, created_at);
