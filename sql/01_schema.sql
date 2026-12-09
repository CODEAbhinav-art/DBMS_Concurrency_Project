-- =============================================================================
-- SeatLock — PostgreSQL Relational Schema DDL (01_schema.sql)
-- Route-Based Concurrency-Safe Railway Reservation & Segment Allocation System
-- Target DBMS: PostgreSQL 17.4
-- Matches Alembic revisions through 4e21f5e477fd
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- 1. Users & Authentication Sessions
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    phone_number VARCHAR(50),
    password_hash VARCHAR(255),
    role VARCHAR(20) NOT NULL DEFAULT 'CUSTOMER',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_user_role CHECK (role IN ('CUSTOMER', 'OPERATOR', 'ADMIN'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email);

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

-- 2. Railway Master Data
CREATE TABLE IF NOT EXISTS stations (
    station_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    station_code VARCHAR(10) NOT NULL,
    station_name VARCHAR(255) NOT NULL,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_stations_station_code ON stations (station_code);

CREATE TABLE IF NOT EXISTS coach_classes (
    class_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    class_code VARCHAR(10) NOT NULL,
    class_name VARCHAR(100) NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_coach_classes_class_code ON coach_classes (class_code);

CREATE TABLE IF NOT EXISTS trains (
    train_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    train_number VARCHAR(20) NOT NULL,
    train_name VARCHAR(255) NOT NULL,
    train_type VARCHAR(50) NOT NULL DEFAULT 'EXPRESS',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_trains_train_number ON trains (train_number);

CREATE TABLE IF NOT EXISTS train_routes (
    route_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    train_id UUID NOT NULL REFERENCES trains (train_id) ON DELETE CASCADE,
    route_code VARCHAR(40) NOT NULL,
    effective_from DATE NOT NULL,
    effective_until DATE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_train_route_code UNIQUE (train_id, route_code),
    CONSTRAINT ck_train_route_effective_range CHECK (effective_until IS NULL OR effective_until >= effective_from)
);
CREATE INDEX IF NOT EXISTS ix_train_routes_train_id ON train_routes (train_id);

CREATE TABLE IF NOT EXISTS route_stops (
    route_stop_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    route_id UUID NOT NULL REFERENCES train_routes (route_id) ON DELETE CASCADE,
    station_id UUID NOT NULL REFERENCES stations (station_id) ON DELETE RESTRICT,
    stop_sequence INTEGER NOT NULL,
    arrival_time TIME,
    departure_time TIME,
    arrival_day_offset INTEGER NOT NULL DEFAULT 0,
    departure_day_offset INTEGER NOT NULL DEFAULT 0,
    distance_from_origin INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT uq_route_stop_sequence UNIQUE (route_id, stop_sequence),
    CONSTRAINT uq_route_stop_station UNIQUE (route_id, station_id),
    CONSTRAINT ck_route_stop_sequence_positive CHECK (stop_sequence >= 1),
    CONSTRAINT ck_route_stop_distance_non_negative CHECK (distance_from_origin >= 0),
    CONSTRAINT ck_route_stop_day_offsets CHECK (arrival_day_offset >= 0 AND departure_day_offset >= 0),
    CONSTRAINT ck_route_stop_day_order CHECK (arrival_day_offset <= departure_day_offset)
);
CREATE INDEX IF NOT EXISTS ix_route_stops_route_id ON route_stops (route_id);
CREATE INDEX IF NOT EXISTS ix_route_stops_station_id ON route_stops (station_id);

-- 3. Scheduling & Dated Train Runs
CREATE TABLE IF NOT EXISTS train_service_days (
    train_id UUID NOT NULL REFERENCES trains (train_id) ON DELETE CASCADE,
    day_of_week SMALLINT NOT NULL,
    PRIMARY KEY (train_id, day_of_week),
    CONSTRAINT ck_train_service_day_valid CHECK (day_of_week BETWEEN 0 AND 6)
);

CREATE TABLE IF NOT EXISTS train_runs (
    train_run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    route_id UUID NOT NULL REFERENCES train_routes (route_id) ON DELETE RESTRICT,
    service_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'SCHEDULED',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_train_run_route_date UNIQUE (route_id, service_date),
    CONSTRAINT ck_train_run_status CHECK (status IN ('SCHEDULED', 'ACTIVE', 'COMPLETED', 'CANCELLED'))
);
CREATE INDEX IF NOT EXISTS ix_train_runs_route_id ON train_runs (route_id);
CREATE INDEX IF NOT EXISTS ix_train_runs_service_date ON train_runs (service_date);

CREATE TABLE IF NOT EXISTS train_run_stops (
    run_stop_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    train_run_id UUID NOT NULL REFERENCES train_runs (train_run_id) ON DELETE CASCADE,
    station_id UUID NOT NULL REFERENCES stations (station_id) ON DELETE RESTRICT,
    stop_sequence INTEGER NOT NULL,
    arrival_at TIMESTAMPTZ,
    departure_at TIMESTAMPTZ,
    distance_from_origin INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT uq_run_stop_seq UNIQUE (train_run_id, stop_sequence),
    CONSTRAINT uq_run_stop_station UNIQUE (train_run_id, station_id),
    CONSTRAINT ck_run_stop_sequence_positive CHECK (stop_sequence >= 1),
    CONSTRAINT ck_run_stop_distance_non_negative CHECK (distance_from_origin >= 0),
    CONSTRAINT ck_run_stop_timestamps_order CHECK (arrival_at IS NULL OR departure_at IS NULL OR arrival_at <= departure_at)
);
CREATE INDEX IF NOT EXISTS ix_train_run_stops_train_run_id ON train_run_stops (train_run_id);
CREATE INDEX IF NOT EXISTS ix_train_run_stops_station_id ON train_run_stops (station_id);

-- 4. Fare Rules
CREATE TABLE IF NOT EXISTS fare_rules (
    fare_rule_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    class_id UUID NOT NULL REFERENCES coach_classes (class_id) ON DELETE RESTRICT,
    base_fare NUMERIC(10, 2) NOT NULL,
    fare_per_km NUMERIC(10, 4) NOT NULL,
    reservation_charge NUMERIC(10, 2) NOT NULL,
    service_charge NUMERIC(10, 2) NOT NULL,
    effective_from DATE NOT NULL,
    effective_until DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_fare_rule_class_effective UNIQUE (class_id, effective_from),
    CONSTRAINT ck_fare_rule_base_non_negative CHECK (base_fare >= 0),
    CONSTRAINT ck_fare_rule_per_km_non_negative CHECK (fare_per_km >= 0),
    CONSTRAINT ck_fare_rule_reservation_non_negative CHECK (reservation_charge >= 0),
    CONSTRAINT ck_fare_rule_service_non_negative CHECK (service_charge >= 0),
    CONSTRAINT ck_fare_rule_effective_range CHECK (effective_until IS NULL OR effective_until >= effective_from)
);
CREATE INDEX IF NOT EXISTS ix_fare_rules_class_id ON fare_rules (class_id);

-- 5. Legacy Trips (preserved additively for compatibility) & Coaches / Physical Seats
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

CREATE TABLE IF NOT EXISTS coaches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trip_id UUID REFERENCES trips (id) ON DELETE CASCADE,
    train_id UUID REFERENCES trains (train_id) ON DELETE CASCADE,
    class_id UUID REFERENCES coach_classes (class_id) ON DELETE RESTRICT,
    coach_position INTEGER,
    coach_code VARCHAR(10) NOT NULL,
    travel_class VARCHAR(10) NOT NULL,
    capacity INTEGER NOT NULL,
    rows INTEGER NOT NULL,
    columns_per_row INTEGER NOT NULL,
    layout_pattern VARCHAR(50) NOT NULL DEFAULT '2-aisle-2-side-2',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_trip_coach UNIQUE (trip_id, coach_code),
    CONSTRAINT ck_coach_owner_present CHECK (
        trip_id IS NOT NULL OR (train_id IS NOT NULL AND class_id IS NOT NULL AND coach_position IS NOT NULL)
    ),
    CONSTRAINT ck_coach_capacity_positive CHECK (capacity > 0),
    CONSTRAINT ck_coach_rows_positive CHECK (rows > 0),
    CONSTRAINT ck_coach_columns_positive CHECK (columns_per_row > 0)
);
CREATE INDEX IF NOT EXISTS ix_coaches_train_id ON coaches (train_id);
CREATE INDEX IF NOT EXISTS ix_coaches_class_id ON coaches (class_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_train_coach_code ON coaches (train_id, coach_code) WHERE train_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_train_coach_position ON coaches (train_id, coach_position) WHERE train_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS seats (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    coach_id UUID NOT NULL REFERENCES coaches (id) ON DELETE CASCADE,
    seat_number VARCHAR(10) NOT NULL,
    row_number INTEGER NOT NULL,
    column_code VARCHAR(5) NOT NULL,
    berth_classification VARCHAR(20) NOT NULL,
    berth_type VARCHAR(20),
    position VARCHAR(20),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_coach_seat_number UNIQUE (coach_id, seat_number),
    CONSTRAINT ck_seat_berth_classification CHECK (
        berth_classification IN ('WINDOW', 'MIDDLE', 'AISLE', 'SIDE_LOWER', 'SIDE_UPPER')
    ),
    CONSTRAINT ck_seat_row_positive CHECK (row_number > 0)
);
CREATE INDEX IF NOT EXISTS ix_seats_coach_id ON seats (coach_id);

CREATE TABLE IF NOT EXISTS run_seats (
    run_seat_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    train_run_id UUID NOT NULL REFERENCES train_runs (train_run_id) ON DELETE CASCADE,
    seat_id UUID NOT NULL REFERENCES seats (id) ON DELETE RESTRICT,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_run_seat_run_seat UNIQUE (train_run_id, seat_id),
    CONSTRAINT uq_run_seat_id_run UNIQUE (run_seat_id, train_run_id)
);
CREATE INDEX IF NOT EXISTS ix_run_seats_train_run_id ON run_seats (train_run_id);
CREATE INDEX IF NOT EXISTS ix_run_seats_seat_id ON run_seats (seat_id);

-- 6. PNR Bookings, Passengers & Segment-Level Seat Allocations
CREATE TABLE IF NOT EXISTS bookings (
    booking_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pnr VARCHAR(20) NOT NULL,
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    train_run_id UUID NOT NULL REFERENCES train_runs (train_run_id) ON DELETE RESTRICT,
    class_id UUID NOT NULL REFERENCES coach_classes (class_id) ON DELETE RESTRICT,
    from_stop_sequence INTEGER NOT NULL,
    to_stop_sequence INTEGER NOT NULL,
    booking_status VARCHAR(20) NOT NULL DEFAULT 'HELD',
    hold_expires_at TIMESTAMPTZ,
    confirmed_at TIMESTAMPTZ,
    cancelled_at TIMESTAMPTZ,
    distance_km INTEGER NOT NULL,
    base_fare NUMERIC(10, 2) NOT NULL,
    distance_charge NUMERIC(10, 2) NOT NULL,
    reservation_charge NUMERIC(10, 2) NOT NULL,
    service_charge NUMERIC(10, 2) NOT NULL,
    per_passenger_fare NUMERIC(10, 2) NOT NULL,
    passenger_count INTEGER NOT NULL,
    total_amount NUMERIC(10, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_booking_stop_order CHECK (from_stop_sequence < to_stop_sequence),
    CONSTRAINT ck_booking_status CHECK (booking_status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')),
    CONSTRAINT ck_booking_passenger_count_positive CHECK (passenger_count >= 1),
    CONSTRAINT ck_booking_amounts_non_negative CHECK (distance_km >= 0 AND total_amount >= 0),
    CONSTRAINT fk_bookings_from_stop FOREIGN KEY (train_run_id, from_stop_sequence)
        REFERENCES train_run_stops (train_run_id, stop_sequence) ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_to_stop FOREIGN KEY (train_run_id, to_stop_sequence)
        REFERENCES train_run_stops (train_run_id, stop_sequence) ON DELETE RESTRICT,
    CONSTRAINT uq_booking_identity_segment UNIQUE (booking_id, train_run_id, from_stop_sequence, to_stop_sequence)
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_bookings_pnr ON bookings (pnr);
CREATE INDEX IF NOT EXISTS ix_bookings_user_id ON bookings (user_id);
CREATE INDEX IF NOT EXISTS ix_bookings_train_run_id ON bookings (train_run_id);

CREATE TABLE IF NOT EXISTS booking_passengers (
    passenger_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id UUID NOT NULL REFERENCES bookings (booking_id) ON DELETE CASCADE,
    passenger_number INTEGER NOT NULL,
    passenger_name VARCHAR(255) NOT NULL,
    age INTEGER NOT NULL,
    gender VARCHAR(16) NOT NULL,
    berth_preference VARCHAR(20),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_booking_passenger_number UNIQUE (booking_id, passenger_number),
    CONSTRAINT uq_passenger_id_booking UNIQUE (passenger_id, booking_id),
    CONSTRAINT ck_booking_passenger_number_positive CHECK (passenger_number >= 1),
    CONSTRAINT ck_booking_passenger_age_valid CHECK (age BETWEEN 1 AND 120),
    CONSTRAINT ck_booking_passenger_gender CHECK (gender IN ('MALE', 'FEMALE', 'OTHER')),
    CONSTRAINT ck_booking_passenger_berth_pref CHECK (
        berth_preference IS NULL OR berth_preference IN
        ('LOWER', 'MIDDLE', 'UPPER', 'SIDE_LOWER', 'SIDE_UPPER', 'WINDOW', 'AISLE', 'NONE')
    )
);
CREATE INDEX IF NOT EXISTS ix_booking_passengers_booking_id ON booking_passengers (booking_id);

CREATE TABLE IF NOT EXISTS seat_allocations (
    allocation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id UUID NOT NULL,
    passenger_id UUID NOT NULL,
    train_run_id UUID NOT NULL,
    run_seat_id UUID NOT NULL,
    from_stop_sequence INTEGER NOT NULL,
    to_stop_sequence INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'HELD',
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_seat_alloc_stop_order CHECK (from_stop_sequence < to_stop_sequence),
    CONSTRAINT ck_seat_alloc_status CHECK (status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')),
    CONSTRAINT fk_alloc_passenger_booking FOREIGN KEY (passenger_id, booking_id)
        REFERENCES booking_passengers (passenger_id, booking_id) ON DELETE CASCADE,
    CONSTRAINT fk_alloc_booking_segment FOREIGN KEY (booking_id, train_run_id, from_stop_sequence, to_stop_sequence)
        REFERENCES bookings (booking_id, train_run_id, from_stop_sequence, to_stop_sequence) ON DELETE CASCADE,
    CONSTRAINT fk_alloc_run_seat FOREIGN KEY (run_seat_id, train_run_id)
        REFERENCES run_seats (run_seat_id, train_run_id) ON DELETE RESTRICT,
    CONSTRAINT fk_alloc_from_stop FOREIGN KEY (train_run_id, from_stop_sequence)
        REFERENCES train_run_stops (train_run_id, stop_sequence) ON DELETE RESTRICT,
    CONSTRAINT fk_alloc_to_stop FOREIGN KEY (train_run_id, to_stop_sequence)
        REFERENCES train_run_stops (train_run_id, stop_sequence) ON DELETE RESTRICT,
    CONSTRAINT excl_seat_allocation_no_overlap EXCLUDE USING gist (
        run_seat_id WITH =,
        int4range(from_stop_sequence, to_stop_sequence, '[)') WITH &&
    ) WHERE (status IN ('HELD', 'CONFIRMED'))
);
CREATE INDEX IF NOT EXISTS ix_seat_allocations_booking_id ON seat_allocations (booking_id);
CREATE INDEX IF NOT EXISTS ix_seat_allocations_run_seat_id ON seat_allocations (run_seat_id);
CREATE INDEX IF NOT EXISTS ix_seat_allocations_train_run_id ON seat_allocations (train_run_id);

-- 7. Legacy TripSeats & Reservations (preserved for backward compatibility)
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
    CONSTRAINT ck_trip_seat_status CHECK (status IN ('AVAILABLE', 'HELD', 'BOOKED', 'DISABLED'))
);

CREATE TABLE IF NOT EXISTS reservations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reservation_reference VARCHAR(32) NOT NULL UNIQUE,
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
    CONSTRAINT fk_reservations_trip_seat_inventory FOREIGN KEY (trip_id, seat_id)
        REFERENCES trip_seats (trip_id, seat_id) ON DELETE RESTRICT,
    CONSTRAINT ck_reservation_status CHECK (status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED'))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_trip_seat
    ON reservations (trip_id, seat_id) WHERE status IN ('HELD', 'CONFIRMED');

-- 8. Supporting Tables: Payment Attempts, Idempotency Records, Outbox Events
CREATE TABLE IF NOT EXISTS payment_attempts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reservation_id UUID REFERENCES reservations (id) ON DELETE RESTRICT,
    booking_id UUID REFERENCES bookings (booking_id) ON DELETE RESTRICT,
    amount NUMERIC(10, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    payment_method VARCHAR(40) NOT NULL DEFAULT 'SIMULATED_CARD',
    status VARCHAR(24) NOT NULL,
    provider_reference VARCHAR(64) NOT NULL,
    failure_reason VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_payment_attempt_status CHECK (status IN ('SUCCEEDED', 'FAILED', 'REJECTED_EXPIRED')),
    CONSTRAINT ck_payment_attempt_parent CHECK (reservation_id IS NOT NULL OR booking_id IS NOT NULL)
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_payment_attempts_provider_reference ON payment_attempts (provider_reference);
CREATE INDEX IF NOT EXISTS ix_payment_attempts_booking_id ON payment_attempts (booking_id);

CREATE TABLE IF NOT EXISTS idempotency_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    idempotency_key VARCHAR(255) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    processing_status VARCHAR(20) NOT NULL DEFAULT 'STARTED',
    stored_response JSONB,
    reservation_id UUID REFERENCES reservations (id) ON DELETE SET NULL,
    booking_id UUID REFERENCES bookings (booking_id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_idempotency_key UNIQUE (user_id, idempotency_key),
    CONSTRAINT ck_idempotency_processing_status CHECK (processing_status IN ('STARTED', 'SUCCEEDED', 'FAILED'))
);

CREATE TABLE IF NOT EXISTS outbox_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type VARCHAR(100) NOT NULL,
    aggregate_id VARCHAR(100) NOT NULL,
    payload JSONB NOT NULL,
    processing_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    retry_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ,
    CONSTRAINT ck_outbox_processing_status CHECK (processing_status IN ('PENDING', 'PROCESSING', 'PUBLISHED', 'FAILED'))
);
CREATE INDEX IF NOT EXISTS ix_outbox_pending_events ON outbox_events (processing_status, created_at);
