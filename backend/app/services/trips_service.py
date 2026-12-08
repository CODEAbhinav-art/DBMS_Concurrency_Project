from typing import List, Optional, Dict
from datetime import datetime, date, timezone, timedelta
import uuid
from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session, selectinload

from app.db.models.trip import Trip
from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip_seat import TripSeat
from app.schemas.trips import TripResponse, CoachResponse, SeatResponse, StationSchema

STATION_METADATA: Dict[str, Dict[str, str]] = {
    "NDLS": {"code": "NDLS", "name": "New Delhi Railway Station", "city": "New Delhi"},
    "NZM": {"code": "NZM", "name": "Hazrat Nizamuddin Railway Station", "city": "New Delhi"},
    "MMCT": {"code": "MMCT", "name": "Mumbai Central", "city": "Mumbai"},
    "CSMT": {"code": "CSMT", "name": "Chhatrapati Shivaji Maharaj Terminus", "city": "Mumbai"},
}


def get_station_schema(code: str) -> StationSchema:
    meta = STATION_METADATA.get(code.upper(), {"code": code, "name": f"{code} Railway Station", "city": code})
    return StationSchema(**meta)


def trip_to_response(trip: Trip, session: Session) -> TripResponse:
    # Compute available seats and total seats across all coaches
    stmt_counts = (
        select(
            func.count(TripSeat.id).label("total_seats"),
            func.count(TripSeat.id).filter(TripSeat.status == "AVAILABLE").label("available_seats"),
        )
        .where(TripSeat.trip_id == trip.id)
    )
    counts = session.execute(stmt_counts).first()
    total_seats = counts.total_seats if counts else 0
    available_seats = counts.available_seats if counts else 0

    duration_minutes = int((trip.arrival_timestamp - trip.departure_timestamp).total_seconds() // 60)

    # Indian Standard Time (IST = UTC+05:30) formatting for rail schedule display
    IST = timezone(timedelta(hours=5, minutes=30))
    dep_ist = trip.departure_timestamp.astimezone(IST)
    arr_ist = trip.arrival_timestamp.astimezone(IST)

    # Primary travel class: preference 2A if available, otherwise first coach
    classes = [c.travel_class for c in trip.coaches] if trip.coaches else ["2A"]
    primary_class = "2A" if "2A" in classes else classes[0]

    return TripResponse(
        id=str(trip.id),
        tripNumber=trip.train_number,
        name=trip.train_name,
        origin=get_station_schema(trip.origin_station_code),
        destination=get_station_schema(trip.destination_station_code),
        departureTime=dep_ist.strftime("%H:%M"),
        arrivalTime=arr_ist.strftime("%H:%M"),
        departureDate=dep_ist.date().isoformat(),
        arrivalDate=arr_ist.date().isoformat(),
        durationMinutes=duration_minutes,
        travelClass=primary_class,
        coachCount=len(trip.coaches),
        totalSeats=total_seats,
        availableSeats=available_seats,
        baseFare=float(trip.base_fare),
        currency=trip.currency,
    )


def list_trips(
    session: Session,
    origin: Optional[str] = None,
    destination: Optional[str] = None,
    travel_date: Optional[str] = None,
    travel_class: Optional[str] = None,
) -> List[TripResponse]:
    query = select(Trip).options(selectinload(Trip.coaches))

    # Origin station filtering
    if origin:
        orig = origin.strip().upper()
        if orig == "ALL_DEL":
            query = query.where(Trip.origin_station_code.in_(["NDLS", "NZM"]))
        elif orig == "ALL_BOM":
            query = query.where(Trip.origin_station_code.in_(["MMCT", "CSMT"]))
        else:
            query = query.where(Trip.origin_station_code == orig)

    # Destination station filtering
    if destination:
        dest = destination.strip().upper()
        if dest == "ALL_BOM":
            query = query.where(Trip.destination_station_code.in_(["MMCT", "CSMT"]))
        elif dest == "ALL_DEL":
            query = query.where(Trip.destination_station_code.in_(["NDLS", "NZM"]))
        else:
            query = query.where(Trip.destination_station_code == dest)

    # Date filtering
    if travel_date:
        parsed_date = date.fromisoformat(travel_date.strip())
        query = query.where(Trip.travel_date == parsed_date)

    # Travel class filtering
    if travel_class:
        query = query.join(Trip.coaches).where(Coach.travel_class == travel_class.strip()).distinct()

    query = query.order_by(Trip.departure_timestamp.asc())
    trips = session.execute(query).scalars().all()
    return [trip_to_response(t, session) for t in trips]


def get_trip_by_id(session: Session, trip_id: str) -> Optional[TripResponse]:
    try:
        t_uuid = uuid.UUID(trip_id)
    except ValueError:
        return None

    stmt = select(Trip).options(selectinload(Trip.coaches)).where(Trip.id == t_uuid)
    trip = session.execute(stmt).scalar_one_or_none()
    if not trip:
        return None
    return trip_to_response(trip, session)


def list_coaches_by_trip(session: Session, trip_id: str) -> List[CoachResponse]:
    try:
        t_uuid = uuid.UUID(trip_id)
    except ValueError:
        return []

    stmt = select(Coach).where(Coach.trip_id == t_uuid).order_by(Coach.coach_code.asc())
    coaches = session.execute(stmt).scalars().all()

    results: List[CoachResponse] = []
    for c in coaches:
        stmt_avail = (
            select(func.count(TripSeat.id))
            .join(Seat, TripSeat.seat_id == Seat.id)
            .where(
                TripSeat.trip_id == t_uuid,
                Seat.coach_id == c.id,
                TripSeat.status == "AVAILABLE",
            )
        )
        avail_count = session.execute(stmt_avail).scalar() or 0

        results.append(
            CoachResponse(
                id=str(c.id),
                tripId=str(c.trip_id),
                code=c.coach_code,
                coachClass=c.travel_class,
                totalSeats=c.capacity,
                availableSeats=avail_count,
                rows=c.rows,
                columnsPerRow=c.columns_per_row,
                layoutPattern=c.layout_pattern,
            )
        )
    return results


def list_seats_by_coach(session: Session, trip_id: str, coach_id: str) -> List[SeatResponse]:
    try:
        t_uuid = uuid.UUID(trip_id)
        c_uuid = uuid.UUID(coach_id)
    except ValueError:
        return []

    stmt = (
        select(Seat, TripSeat, Coach.coach_code)
        .join(Coach, Seat.coach_id == Coach.id)
        .join(
            TripSeat,
            and_(
                TripSeat.seat_id == Seat.id,
                TripSeat.trip_id == t_uuid,
            ),
        )
        .where(Seat.coach_id == c_uuid)
        .order_by(Seat.row_number.asc(), Seat.column_code.asc())
    )

    rows = session.execute(stmt).all()
    results: List[SeatResponse] = []
    for seat, trip_seat, coach_code in rows:
        results.append(
            SeatResponse(
                id=str(seat.id),
                tripId=str(trip_seat.trip_id),
                coachId=str(seat.coach_id),
                coachCode=coach_code,
                seatNumber=seat.seat_number,
                rowNumber=seat.row_number,
                columnLetter=seat.column_code,
                position=seat.berth_classification,
                inventoryStatus=trip_seat.status,
                priceModifier=float(trip_seat.fare_surcharge),
                heldExpiresAt=trip_seat.held_expires_at.isoformat() if trip_seat.held_expires_at else None,
            )
        )
    return results
