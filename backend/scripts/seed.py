import os
import sys
from datetime import datetime, date, time, timezone, timedelta
from decimal import Decimal
import uuid

# Add parent directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select
from app.db.session import SessionLocal
from app.db.models.user import User
from app.db.models.trip import Trip
from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip_seat import TripSeat
from app.db.models.reservation import Reservation
from app.services.auth_service import hash_password
from app.services.pricing import calculate_pricing

# Berth classifications and surcharges matching frontend seatClassification.ts
BERTH_CONFIG = {
    "A": ("WINDOW", Decimal("50.00")),
    "B": ("AISLE", Decimal("0.00")),
    "C": ("AISLE", Decimal("0.00")),
    "D": ("WINDOW", Decimal("50.00")),
    "E": ("SIDE_LOWER", Decimal("50.00")),
    "F": ("SIDE_UPPER", Decimal("0.00")),
}


def seed_database() -> None:
    session = SessionLocal()
    try:
        print("🌱 Seeding SeatLock PostgreSQL Database...")

        # 1. Seed Users (with scrypt password hashes for dev sign-in)
        sample_users = [
            {"full_name": "Arjun Mehta", "email": "arjun@example.com", "phone_number": "+91 98765 43210", "role": "CUSTOMER", "password_hash": hash_password("SeatLock@123")},
            {"full_name": "Arjun Mehta", "email": "arjun.mehta@example.com", "phone_number": "+91 98765 43210", "role": "CUSTOMER", "password_hash": hash_password("SeatLock@123")},
            {"full_name": "Priya Sharma", "email": "priya.sharma@example.com", "phone_number": "+91 98123 45678", "role": "CUSTOMER", "password_hash": hash_password("SeatLock@123")},
            {"full_name": "Rohan Verma", "email": "rohan.verma@example.com", "phone_number": "+91 98987 65432", "role": "CUSTOMER", "password_hash": hash_password("SeatLock@123")},
            {"full_name": "Ananya Iyer", "email": "ananya.iyer@example.com", "phone_number": "+91 97654 32109", "role": "CUSTOMER", "password_hash": hash_password("SeatLock@123")},
            {"full_name": "SeatLock Operator", "email": "operator@seatlock.dev", "phone_number": "+91 90000 00001", "role": "OPERATOR", "password_hash": hash_password("Operator@123")},
        ]

        users_by_email = {}
        for u_data in sample_users:
            stmt = select(User).where(User.email == u_data["email"])
            existing = session.execute(stmt).scalar_one_or_none()
            if not existing:
                new_user = User(**u_data)
                session.add(new_user)
                session.flush()
                users_by_email[u_data["email"]] = new_user
                print(f"  + User created: {u_data['full_name']} ({u_data['email']}, role={u_data['role']})")
            else:
                if not existing.password_hash:
                    existing.password_hash = u_data["password_hash"]
                if existing.role != u_data["role"]:
                    existing.role = u_data["role"]
                session.flush()
                users_by_email[u_data["email"]] = existing
                print(f"  = User synced: {u_data['full_name']} ({u_data['email']})")

        # 2. Seed Trips
        travel_date = date(2026, 11, 10)
        ist = timezone(timedelta(hours=5, minutes=30))
        trips_data = [
            {
                "train_number": "12951",
                "train_name": "Mumbai Rajdhani Express",
                "origin_station_code": "NDLS",
                "destination_station_code": "MMCT",
                "departure_timestamp": datetime(2026, 11, 10, 16, 55, tzinfo=ist),
                "arrival_timestamp": datetime(2026, 11, 11, 8, 35, tzinfo=ist),
                "travel_date": travel_date,
                "base_fare": Decimal("1100.00"),
                "currency": "INR",
            },
            {
                "train_number": "12953",
                "train_name": "August Kranti Rajdhani Express",
                "origin_station_code": "NZM",
                "destination_station_code": "MMCT",
                "departure_timestamp": datetime(2026, 11, 10, 17, 15, tzinfo=ist),
                "arrival_timestamp": datetime(2026, 11, 11, 10, 5, tzinfo=ist),
                "travel_date": travel_date,
                "base_fare": Decimal("1050.00"),
                "currency": "INR",
            },
        ]

        trips_by_train = {}
        for t_data in trips_data:
            stmt = select(Trip).where(
                Trip.train_number == t_data["train_number"],
                Trip.travel_date == t_data["travel_date"],
            )
            existing = session.execute(stmt).scalar_one_or_none()
            if not existing:
                new_trip = Trip(**t_data)
                session.add(new_trip)
                session.flush()
                trips_by_train[t_data["train_number"]] = new_trip
                print(f"  + Trip created: {t_data['train_number']} {t_data['train_name']}")
            else:
                trips_by_train[t_data["train_number"]] = existing
                print(f"  = Trip exists: {t_data['train_number']}")

        # 3. Seed Coaches and Seats for All Trips
        coaches_config = [
            {"coach_code": "B1", "travel_class": "2A", "capacity": 48, "rows": 8, "columns_per_row": 6, "layout_pattern": "2-aisle-2-side-2"},
            {"coach_code": "B2", "travel_class": "2A", "capacity": 48, "rows": 8, "columns_per_row": 6, "layout_pattern": "2-aisle-2-side-2"},
            {"coach_code": "A1", "travel_class": "1A", "capacity": 24, "rows": 6, "columns_per_row": 4, "layout_pattern": "2-aisle-2"},
        ]

        for train_number, trip in trips_by_train.items():
            print(f"  -> Seeding coach and seat inventory for Train {train_number}...")
            for c_data in coaches_config:
                stmt = select(Coach).where(
                    Coach.trip_id == trip.id,
                    Coach.coach_code == c_data["coach_code"],
                )
                coach = session.execute(stmt).scalar_one_or_none()
                if not coach:
                    coach = Coach(trip_id=trip.id, **c_data)
                    session.add(coach)
                    session.flush()
                    print(f"    + Coach created: {c_data['coach_code']} ({c_data['travel_class']}) for {train_number}")
                else:
                    print(f"    = Coach exists: {c_data['coach_code']} for {train_number}")

                cols = ["A", "B", "C", "D", "E", "F"] if coach.columns_per_row == 6 else ["A", "B", "C", "D"]

                for row in range(1, coach.rows + 1):
                    for col in cols:
                        seat_num = f"{row}{col}"
                        berth, surcharge = BERTH_CONFIG.get(col, ("AISLE", Decimal("0.00")))
                        if coach.travel_class == "1A":
                            berth = "WINDOW" if col in ("A", "D") else "AISLE"
                            surcharge = Decimal("100.00") if col in ("A", "D") else Decimal("50.00")

                        # Check or create Seat
                        stmt = select(Seat).where(Seat.coach_id == coach.id, Seat.seat_number == seat_num)
                        seat = session.execute(stmt).scalar_one_or_none()
                        if not seat:
                            seat = Seat(
                                coach_id=coach.id,
                                seat_number=seat_num,
                                row_number=row,
                                column_code=col,
                                berth_classification=berth,
                            )
                            session.add(seat)
                            session.flush()

                        # Check or create TripSeat inventory
                        stmt = select(TripSeat).where(TripSeat.trip_id == trip.id, TripSeat.seat_id == seat.id)
                        trip_seat = session.execute(stmt).scalar_one_or_none()
                        if not trip_seat:
                            inv_status = "AVAILABLE"
                            held_expires = None

                            if coach.coach_code == "B2":
                                if seat_num in ("3A", "3B", "7D"):
                                    inv_status = "BOOKED"
                                elif seat_num in ("2E", "4F"):
                                    inv_status = "HELD"
                                    held_expires = datetime.now(timezone.utc) + timedelta(minutes=10)
                                elif seat_num == "8E":
                                    inv_status = "DISABLED"

                            trip_seat = TripSeat(
                                trip_id=trip.id,
                                seat_id=seat.id,
                                status=inv_status,
                                fare_surcharge=surcharge,
                                held_expires_at=held_expires,
                            )
                            session.add(trip_seat)
                            session.flush()

                        # Ensure seeded BOOKED / HELD trip_seats always have backing Reservation records
                        if trip_seat.status in ("BOOKED", "HELD"):
                            existing_active = session.execute(
                                select(Reservation).where(
                                    Reservation.trip_id == trip.id,
                                    Reservation.seat_id == seat.id,
                                    Reservation.status.in_(["HELD", "CONFIRMED"]),
                                )
                            ).scalar_one_or_none()
                            if not existing_active:
                                pricing = calculate_pricing(trip.base_fare, trip_seat.fare_surcharge)
                                seed_user = (
                                    users_by_email["priya.sharma@example.com"]
                                    if trip_seat.status == "BOOKED"
                                    else users_by_email["rohan.verma@example.com"]
                                )
                                now_utc = datetime.now(timezone.utc)
                                if trip_seat.status == "HELD" and (
                                    not trip_seat.held_expires_at or trip_seat.held_expires_at <= now_utc
                                ):
                                    trip_seat.held_expires_at = now_utc + timedelta(minutes=10)
                                res_status = "CONFIRMED" if trip_seat.status == "BOOKED" else "HELD"
                                ref = f"SL-SEED-{train_number}-{coach.coach_code}-{seat_num}"
                                session.add(
                                    Reservation(
                                        reservation_reference=ref,
                                        user_id=seed_user.id,
                                        trip_id=trip.id,
                                        seat_id=seat.id,
                                        status=res_status,
                                        hold_expiration_timestamp=trip_seat.held_expires_at if res_status == "HELD" else None,
                                        confirmation_timestamp=now_utc if res_status == "CONFIRMED" else None,
                                        base_fare=pricing.base_fare,
                                        seat_surcharge=pricing.berth_modifier,
                                        reservation_fee=pricing.reservation_fee,
                                        service_charge=pricing.service_fee,
                                        total_amount=pricing.total_amount,
                                        currency=trip.currency,
                                    )
                                )

        session.commit()
        print("✅ Deterministic seed completed successfully!")

    except Exception as exc:
        session.rollback()
        print(f"❌ Error during seed: {exc}")
        raise
    finally:
        session.close()


if __name__ == "__main__":
    seed_database()
