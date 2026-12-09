"""add_route_based_bookings_and_segment_allocations

Revision ID: 4e21f5e477fd
Revises: 9ed2991b612e
Create Date: 2026-12-08 20:18:50.049475

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "4e21f5e477fd"
down_revision: Union[str, Sequence[str], None] = "9ed2991b612e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additively introduce route-based railway entities and segment-level seat allocation."""
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    # 1. Master stations
    op.create_table(
        "stations",
        sa.Column("station_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("station_code", sa.String(length=10), nullable=False),
        sa.Column("station_name", sa.String(length=255), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_stations_station_code", "stations", ["station_code"], unique=True)

    # 2. Coach classes
    op.create_table(
        "coach_classes",
        sa.Column("class_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("class_code", sa.String(length=10), nullable=False),
        sa.Column("class_name", sa.String(length=100), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_coach_classes_class_code", "coach_classes", ["class_code"], unique=True)

    # 3. Trains
    op.create_table(
        "trains",
        sa.Column("train_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("train_number", sa.String(length=20), nullable=False),
        sa.Column("train_name", sa.String(length=255), nullable=False),
        sa.Column("train_type", sa.String(length=50), server_default="EXPRESS", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trains_train_number", "trains", ["train_number"], unique=True)

    # 4. Directional train routes
    op.create_table(
        "train_routes",
        sa.Column("route_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "train_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trains.train_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("route_code", sa.String(length=40), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("train_id", "route_code", name="uq_train_route_code"),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_train_route_effective_range",
        ),
    )
    op.create_index("ix_train_routes_train_id", "train_routes", ["train_id"])

    # 5. Ordered route stops
    op.create_table(
        "route_stops",
        sa.Column("route_stop_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "route_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("train_routes.route_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "station_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stations.station_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("stop_sequence", sa.Integer(), nullable=False),
        sa.Column("arrival_time", sa.Time(), nullable=True),
        sa.Column("departure_time", sa.Time(), nullable=True),
        sa.Column("arrival_day_offset", sa.Integer(), server_default="0", nullable=False),
        sa.Column("departure_day_offset", sa.Integer(), server_default="0", nullable=False),
        sa.Column("distance_from_origin", sa.Integer(), server_default="0", nullable=False),
        sa.UniqueConstraint("route_id", "stop_sequence", name="uq_route_stop_sequence"),
        sa.UniqueConstraint("route_id", "station_id", name="uq_route_stop_station"),
        sa.CheckConstraint("stop_sequence >= 1", name="ck_route_stop_sequence_positive"),
        sa.CheckConstraint("distance_from_origin >= 0", name="ck_route_stop_distance_non_negative"),
        sa.CheckConstraint(
            "arrival_day_offset >= 0 AND departure_day_offset >= 0",
            name="ck_route_stop_day_offsets",
        ),
        sa.CheckConstraint("arrival_day_offset <= departure_day_offset", name="ck_route_stop_day_order"),
    )
    op.create_index("ix_route_stops_route_id", "route_stops", ["route_id"])
    op.create_index("ix_route_stops_station_id", "route_stops", ["station_id"])

    # 6. Operating weekdays per train
    op.create_table(
        "train_service_days",
        sa.Column(
            "train_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trains.train_id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("day_of_week", sa.SmallInteger(), primary_key=True, nullable=False),
        sa.CheckConstraint("day_of_week BETWEEN 0 AND 6", name="ck_train_service_day_valid"),
    )

    # 7. Dated train runs
    op.create_table(
        "train_runs",
        sa.Column("train_run_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "route_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("train_routes.route_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="SCHEDULED", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("route_id", "service_date", name="uq_train_run_route_date"),
        sa.CheckConstraint(
            "status IN ('SCHEDULED', 'ACTIVE', 'COMPLETED', 'CANCELLED')",
            name="ck_train_run_status",
        ),
    )
    op.create_index("ix_train_runs_route_id", "train_runs", ["route_id"])
    op.create_index("ix_train_runs_service_date", "train_runs", ["service_date"])

    # 8. Dated timetable snapshots
    op.create_table(
        "train_run_stops",
        sa.Column("run_stop_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "train_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("train_runs.train_run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "station_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stations.station_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("stop_sequence", sa.Integer(), nullable=False),
        sa.Column("arrival_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("departure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("distance_from_origin", sa.Integer(), server_default="0", nullable=False),
        sa.UniqueConstraint("train_run_id", "stop_sequence", name="uq_run_stop_seq"),
        sa.UniqueConstraint("train_run_id", "station_id", name="uq_run_stop_station"),
        sa.CheckConstraint("stop_sequence >= 1", name="ck_run_stop_sequence_positive"),
        sa.CheckConstraint("distance_from_origin >= 0", name="ck_run_stop_distance_non_negative"),
        sa.CheckConstraint(
            "arrival_at IS NULL OR departure_at IS NULL OR arrival_at <= departure_at",
            name="ck_run_stop_timestamps_order",
        ),
    )
    op.create_index("ix_train_run_stops_train_run_id", "train_run_stops", ["train_run_id"])
    op.create_index("ix_train_run_stops_station_id", "train_run_stops", ["station_id"])

    # 9. Fare rules
    op.create_table(
        "fare_rules",
        sa.Column("fare_rule_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "class_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("coach_classes.class_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("base_fare", sa.Numeric(10, 2), nullable=False),
        sa.Column("fare_per_km", sa.Numeric(10, 4), nullable=False),
        sa.Column("reservation_charge", sa.Numeric(10, 2), nullable=False),
        sa.Column("service_charge", sa.Numeric(10, 2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("class_id", "effective_from", name="uq_fare_rule_class_effective"),
        sa.CheckConstraint("base_fare >= 0", name="ck_fare_rule_base_non_negative"),
        sa.CheckConstraint("fare_per_km >= 0", name="ck_fare_rule_per_km_non_negative"),
        sa.CheckConstraint("reservation_charge >= 0", name="ck_fare_rule_reservation_non_negative"),
        sa.CheckConstraint("service_charge >= 0", name="ck_fare_rule_service_non_negative"),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_fare_rule_effective_range",
        ),
    )
    op.create_index("ix_fare_rules_class_id", "fare_rules", ["class_id"])

    # 10. Additively adapt existing coaches & seats tables while preserving legacy data
    op.alter_column("coaches", "trip_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True)
    op.add_column("coaches", sa.Column("train_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("coaches", sa.Column("class_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("coaches", sa.Column("coach_position", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_coaches_train_id", "coaches", "trains", ["train_id"], ["train_id"], ondelete="CASCADE")
    op.create_foreign_key("fk_coaches_class_id", "coaches", "coach_classes", ["class_id"], ["class_id"], ondelete="RESTRICT")
    op.create_index("ix_coaches_train_id", "coaches", ["train_id"])
    op.create_index("ix_coaches_class_id", "coaches", ["class_id"])
    op.create_index(
        "uq_train_coach_code",
        "coaches",
        ["train_id", "coach_code"],
        unique=True,
        postgresql_where=sa.text("train_id IS NOT NULL"),
    )
    op.create_index(
        "uq_train_coach_position",
        "coaches",
        ["train_id", "coach_position"],
        unique=True,
        postgresql_where=sa.text("train_id IS NOT NULL"),
    )
    op.create_check_constraint(
        "ck_coach_owner_present",
        "coaches",
        "trip_id IS NOT NULL OR (train_id IS NOT NULL AND class_id IS NOT NULL AND coach_position IS NOT NULL)",
    )

    op.add_column("seats", sa.Column("berth_type", sa.String(length=20), nullable=True))
    op.add_column("seats", sa.Column("position", sa.String(length=20), nullable=True))

    # 11. Run seats (per-run physical inventory, without global availability flag)
    op.create_table(
        "run_seats",
        sa.Column("run_seat_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "train_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("train_runs.train_run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "seat_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("seats.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("is_enabled", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("train_run_id", "seat_id", name="uq_run_seat_run_seat"),
        sa.UniqueConstraint("run_seat_id", "train_run_id", name="uq_run_seat_id_run"),
    )
    op.create_index("ix_run_seats_train_run_id", "run_seats", ["train_run_id"])
    op.create_index("ix_run_seats_seat_id", "run_seats", ["seat_id"])

    # 12. PNR bookings
    op.create_table(
        "bookings",
        sa.Column("booking_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("pnr", sa.String(length=20), nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "train_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("train_runs.train_run_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "class_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("coach_classes.class_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("from_stop_sequence", sa.Integer(), nullable=False),
        sa.Column("to_stop_sequence", sa.Integer(), nullable=False),
        sa.Column("booking_status", sa.String(length=20), server_default="HELD", nullable=False),
        sa.Column("hold_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("distance_km", sa.Integer(), nullable=False),
        sa.Column("base_fare", sa.Numeric(10, 2), nullable=False),
        sa.Column("distance_charge", sa.Numeric(10, 2), nullable=False),
        sa.Column("reservation_charge", sa.Numeric(10, 2), nullable=False),
        sa.Column("service_charge", sa.Numeric(10, 2), nullable=False),
        sa.Column("per_passenger_fare", sa.Numeric(10, 2), nullable=False),
        sa.Column("passenger_count", sa.Integer(), nullable=False),
        sa.Column("total_amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("from_stop_sequence < to_stop_sequence", name="ck_booking_stop_order"),
        sa.CheckConstraint(
            "booking_status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')",
            name="ck_booking_status",
        ),
        sa.CheckConstraint("passenger_count >= 1", name="ck_booking_passenger_count_positive"),
        sa.CheckConstraint("distance_km >= 0 AND total_amount >= 0", name="ck_booking_amounts_non_negative"),
        sa.ForeignKeyConstraint(
            ["train_run_id", "from_stop_sequence"],
            ["train_run_stops.train_run_id", "train_run_stops.stop_sequence"],
            name="fk_bookings_from_stop",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["train_run_id", "to_stop_sequence"],
            ["train_run_stops.train_run_id", "train_run_stops.stop_sequence"],
            name="fk_bookings_to_stop",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "booking_id",
            "train_run_id",
            "from_stop_sequence",
            "to_stop_sequence",
            name="uq_booking_identity_segment",
        ),
    )
    op.create_index("ix_bookings_pnr", "bookings", ["pnr"], unique=True)
    op.create_index("ix_bookings_user_id", "bookings", ["user_id"])
    op.create_index("ix_bookings_train_run_id", "bookings", ["train_run_id"])
    op.create_index("ix_bookings_class_id", "bookings", ["class_id"])

    # 13. Booking passengers
    op.create_table(
        "booking_passengers",
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bookings.booking_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("passenger_number", sa.Integer(), nullable=False),
        sa.Column("passenger_name", sa.String(length=255), nullable=False),
        sa.Column("age", sa.Integer(), nullable=False),
        sa.Column("gender", sa.String(length=16), nullable=False),
        sa.Column("berth_preference", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("booking_id", "passenger_number", name="uq_booking_passenger_number"),
        sa.UniqueConstraint("passenger_id", "booking_id", name="uq_passenger_id_booking"),
        sa.CheckConstraint("passenger_number >= 1", name="ck_booking_passenger_number_positive"),
        sa.CheckConstraint("age BETWEEN 1 AND 120", name="ck_booking_passenger_age_valid"),
        sa.CheckConstraint("gender IN ('MALE', 'FEMALE', 'OTHER')", name="ck_booking_passenger_gender"),
        sa.CheckConstraint(
            "berth_preference IS NULL OR berth_preference IN "
            "('LOWER', 'MIDDLE', 'UPPER', 'SIDE_LOWER', 'SIDE_UPPER', 'WINDOW', 'AISLE', 'NONE')",
            name="ck_booking_passenger_berth_pref",
        ),
    )
    op.create_index("ix_booking_passengers_booking_id", "booking_passengers", ["booking_id"])

    # 14. Segment-level seat allocations with PostgreSQL GiST half-open interval exclusion
    op.create_table(
        "seat_allocations",
        sa.Column("allocation_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("booking_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("train_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_seat_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_stop_sequence", sa.Integer(), nullable=False),
        sa.Column("to_stop_sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="HELD", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("from_stop_sequence < to_stop_sequence", name="ck_seat_alloc_stop_order"),
        sa.CheckConstraint(
            "status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')",
            name="ck_seat_alloc_status",
        ),
        sa.ForeignKeyConstraint(
            ["passenger_id", "booking_id"],
            ["booking_passengers.passenger_id", "booking_passengers.booking_id"],
            name="fk_alloc_passenger_booking",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["booking_id", "train_run_id", "from_stop_sequence", "to_stop_sequence"],
            [
                "bookings.booking_id",
                "bookings.train_run_id",
                "bookings.from_stop_sequence",
                "bookings.to_stop_sequence",
            ],
            name="fk_alloc_booking_segment",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_seat_id", "train_run_id"],
            ["run_seats.run_seat_id", "run_seats.train_run_id"],
            name="fk_alloc_run_seat",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["train_run_id", "from_stop_sequence"],
            ["train_run_stops.train_run_id", "train_run_stops.stop_sequence"],
            name="fk_alloc_from_stop",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["train_run_id", "to_stop_sequence"],
            ["train_run_stops.train_run_id", "train_run_stops.stop_sequence"],
            name="fk_alloc_to_stop",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_seat_allocations_booking_id", "seat_allocations", ["booking_id"])
    op.create_index("ix_seat_allocations_passenger_id", "seat_allocations", ["passenger_id"])
    op.create_index("ix_seat_allocations_train_run_id", "seat_allocations", ["train_run_id"])
    op.create_index("ix_seat_allocations_run_seat_id", "seat_allocations", ["run_seat_id"])
    op.create_index("ix_seat_allocations_expires_at", "seat_allocations", ["expires_at"])

    op.execute(
        """
        ALTER TABLE seat_allocations
        ADD CONSTRAINT excl_seat_allocation_no_overlap
        EXCLUDE USING gist (
            run_seat_id WITH =,
            int4range(from_stop_sequence, to_stop_sequence, '[)') WITH &&
        )
        WHERE (status IN ('HELD', 'CONFIRMED'))
        """
    )

    # 15. Adapt payment_attempts & idempotency_records additively for bookings
    op.alter_column(
        "payment_attempts",
        "reservation_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.add_column("payment_attempts", sa.Column("booking_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_payment_attempts_booking_id",
        "payment_attempts",
        "bookings",
        ["booking_id"],
        ["booking_id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_payment_attempts_booking_id", "payment_attempts", ["booking_id"])
    op.create_check_constraint(
        "ck_payment_attempt_parent",
        "payment_attempts",
        "reservation_id IS NOT NULL OR booking_id IS NOT NULL",
    )

    op.add_column("idempotency_records", sa.Column("booking_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_idempotency_records_booking_id",
        "idempotency_records",
        "bookings",
        ["booking_id"],
        ["booking_id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_idempotency_records_booking_id", "idempotency_records", ["booking_id"])


def downgrade() -> None:
    """Revert route-based tables and column additions without losing legacy reservation tables."""
    op.drop_index("ix_idempotency_records_booking_id", table_name="idempotency_records")
    op.drop_constraint("fk_idempotency_records_booking_id", "idempotency_records", type_="foreignkey")
    op.drop_column("idempotency_records", "booking_id")

    op.drop_constraint("ck_payment_attempt_parent", "payment_attempts", type_="check")
    op.drop_index("ix_payment_attempts_booking_id", table_name="payment_attempts")
    op.drop_constraint("fk_payment_attempts_booking_id", "payment_attempts", type_="foreignkey")
    op.drop_column("payment_attempts", "booking_id")
    op.alter_column(
        "payment_attempts",
        "reservation_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )

    op.execute("ALTER TABLE seat_allocations DROP CONSTRAINT IF EXISTS excl_seat_allocation_no_overlap")
    op.drop_table("seat_allocations")
    op.drop_table("booking_passengers")
    op.drop_table("bookings")
    op.drop_table("run_seats")

    op.drop_column("seats", "position")
    op.drop_column("seats", "berth_type")

    op.drop_constraint("ck_coach_owner_present", "coaches", type_="check")
    op.drop_index("uq_train_coach_position", table_name="coaches")
    op.drop_index("uq_train_coach_code", table_name="coaches")
    op.drop_index("ix_coaches_class_id", table_name="coaches")
    op.drop_index("ix_coaches_train_id", table_name="coaches")
    op.drop_constraint("fk_coaches_class_id", "coaches", type_="foreignkey")
    op.drop_constraint("fk_coaches_train_id", "coaches", type_="foreignkey")
    op.drop_column("coaches", "coach_position")
    op.drop_column("coaches", "class_id")
    op.drop_column("coaches", "train_id")
    op.alter_column("coaches", "trip_id", existing_type=postgresql.UUID(as_uuid=True), nullable=False)

    op.drop_table("fare_rules")
    op.drop_table("train_run_stops")
    op.drop_table("train_runs")
    op.drop_table("train_service_days")
    op.drop_table("route_stops")
    op.drop_table("train_routes")
    op.drop_table("trains")
    op.drop_table("coach_classes")
    op.drop_table("stations")
