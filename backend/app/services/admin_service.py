"""
Admin Management Service for Route-Based SeatLock.

Covers:
- Dashboard telemetry from PostgreSQL
- Stations CRUD & activation/deactivation
- Trains CRUD & operating weekday configuration
- Directional routes & ordered intermediate stops validation
- Dated train run schedule generation & cancellation
- Coach, physical seat, and RunSeat maintenance
- Fare rules configuration
- PNR booking lookup & policy-compliant cancellation
"""
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional, Tuple
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.db.models.booking import Booking, SeatAllocation
from app.db.models.coach import Coach
from app.db.models.coach_class import CoachClass, FareRule
from app.db.models.seat import Seat
from app.db.models.station import Station
from app.db.models.train import RouteStop, Train, TrainRoute, TrainServiceDay
from app.db.models.train_run import RunSeat, TrainRun, TrainRunStop
from app.schemas.admin import (
    AdminCoachItem,
    AdminDashboardResponse,
    AdminFareRuleItem,
    AdminRouteItem,
    AdminRouteStopItem,
    AdminRunSeatItem,
    AdminSeatItem,
    AdminStationItem,
    AdminTrainItem,
    AdminTrainRunItem,
    CreateCoachRequest,
    CreateRouteRequest,
    CreateRouteStopRequest,
    CreateSeatRequest,
    CreateStationRequest,
    CreateTrainRequest,
    GenerateScheduleRequest,
    GenerateScheduleResponse,
    RouteStopInput,
    SaveRouteStopsRequest,
    UpdateCoachRequest,
    UpdateFareRuleRequest,
    UpdateRouteRequest,
    UpdateRouteStopRequest,
    UpdateSeatRequest,
    UpdateStationRequest,
    UpdateTrainRequest,
)
from app.services.railway_booking_service import build_booking_detail_response
from app.services.route_run_service import ensure_train_run_for_route_date
from app.services.seed_railway import (
    BAY_6_CONFIG,
    CHAIR_CAR_4_CONFIG,
    FIRST_AC_4_CONFIG,
    _build_coach_seats,
)

CLASS_COACH_DEFAULTS = {
    "1A": (24, 6, 4, "2-aisle-2", FIRST_AC_4_CONFIG),
    "2A": (48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
    "3A": (48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
    "SL": (48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
    "CC": (40, 10, 4, "2-aisle-2", CHAIR_CAR_4_CONFIG),
    "2S": (40, 10, 4, "2-aisle-2", CHAIR_CAR_4_CONFIG),
}


def _parse_time_opt(val: Optional[str], field_label: str) -> Optional[time]:
    if val is None or not val.strip():
        return None
    s = val.strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).time()
        except ValueError:
            continue
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={"code": "INVALID_TIME_FORMAT", "message": f"Invalid time '{val}' for {field_label}. Expected HH:MM."},
    )


def _fmt_time_opt(t: Optional[time]) -> Optional[str]:
    return t.strftime("%H:%M") if t is not None else None


# ---------------------------------------------------------------------------
# 1. Dashboard
# ---------------------------------------------------------------------------
def get_dashboard(session: Session) -> AdminDashboardResponse:
    total_stations = session.execute(select(func.count(Station.station_id))).scalar_one()
    active_stations = session.execute(
        select(func.count(Station.station_id)).where(Station.is_active.is_(True))
    ).scalar_one()

    total_trains = session.execute(select(func.count(Train.train_id))).scalar_one()
    active_trains = session.execute(
        select(func.count(Train.train_id)).where(Train.is_active.is_(True))
    ).scalar_one()

    active_routes = session.execute(
        select(func.count(TrainRoute.route_id)).where(TrainRoute.is_active.is_(True))
    ).scalar_one()
    scheduled_runs = session.execute(
        select(func.count(TrainRun.train_run_id)).where(TrainRun.status.in_(["SCHEDULED", "ACTIVE"]))
    ).scalar_one()

    total_coaches = session.execute(
        select(func.count(Coach.id)).where(Coach.train_id.is_not(None))
    ).scalar_one()
    total_seats = session.execute(
        select(func.count(Seat.id)).join(Coach, Coach.id == Seat.coach_id).where(Coach.train_id.is_not(None))
    ).scalar_one()

    booking_counts = dict(
        session.execute(
            select(Booking.booking_status, func.count(Booking.booking_id)).group_by(Booking.booking_status)
        ).all()
    )
    total_bookings = sum(booking_counts.values())

    recent_rows = (
        session.execute(select(Booking).order_by(Booking.created_at.desc()).limit(10))
        .scalars()
        .all()
    )
    recent_bookings = [build_booking_detail_response(session, b) for b in recent_rows]

    return AdminDashboardResponse(
        totalStations=int(total_stations),
        activeStations=int(active_stations),
        totalTrains=int(total_trains),
        activeTrains=int(active_trains),
        activeRoutes=int(active_routes),
        scheduledRuns=int(scheduled_runs),
        totalCoaches=int(total_coaches),
        totalSeats=int(total_seats),
        totalBookings=int(total_bookings),
        confirmedBookings=int(booking_counts.get("CONFIRMED", 0)),
        cancelledBookings=int(booking_counts.get("CANCELLED", 0)),
        heldBookings=int(booking_counts.get("HELD", 0)),
        recentBookings=recent_bookings,
    )


# ---------------------------------------------------------------------------
# 2. Stations Management
# ---------------------------------------------------------------------------
def list_stations(session: Session, q: Optional[str] = None) -> List[AdminStationItem]:
    stmt = select(Station).order_by(Station.station_code.asc())
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Station.station_code.ilike(like),
                Station.station_name.ilike(like),
                Station.city.ilike(like),
            )
        )
    stations = session.execute(stmt).scalars().all()
    counts = dict(
        session.execute(
            select(RouteStop.station_id, func.count(RouteStop.route_stop_id)).group_by(RouteStop.station_id)
        ).all()
    )
    return [
        AdminStationItem(
            stationId=s.station_id,
            stationCode=s.station_code,
            stationName=s.station_name,
            city=s.city,
            state=s.state,
            isActive=s.is_active,
            routeStopCount=int(counts.get(s.station_id, 0)),
            createdAt=s.created_at,
        )
        for s in stations
    ]


def create_station(session: Session, payload: CreateStationRequest) -> AdminStationItem:
    dup = session.execute(
        select(Station).where(Station.station_code == payload.stationCode)
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_STATION_CODE",
                "message": f"Station code '{payload.stationCode}' already exists.",
            },
        )
    st = Station(
        station_code=payload.stationCode,
        station_name=payload.stationName,
        city=payload.city,
        state=payload.state,
        is_active=payload.isActive,
    )
    session.add(st)
    session.commit()
    session.refresh(st)
    return AdminStationItem(
        stationId=st.station_id,
        stationCode=st.station_code,
        stationName=st.station_name,
        city=st.city,
        state=st.state,
        isActive=st.is_active,
        routeStopCount=0,
        createdAt=st.created_at,
    )


def update_station(session: Session, station_id: uuid.UUID, payload: UpdateStationRequest) -> AdminStationItem:
    st = session.get(Station, station_id)
    if not st:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "STATION_NOT_FOUND", "message": "Station not found."},
        )
    dup = session.execute(
        select(Station).where(
            Station.station_code == payload.stationCode,
            Station.station_id != station_id,
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_STATION_CODE",
                "message": f"Station code '{payload.stationCode}' belongs to another station.",
            },
        )
    st.station_code = payload.stationCode
    st.station_name = payload.stationName
    st.city = payload.city
    st.state = payload.state
    st.is_active = payload.isActive
    session.commit()
    stop_cnt = session.execute(
        select(func.count(RouteStop.route_stop_id)).where(RouteStop.station_id == station_id)
    ).scalar_one()
    return AdminStationItem(
        stationId=st.station_id,
        stationCode=st.station_code,
        stationName=st.station_name,
        city=st.city,
        state=st.state,
        isActive=st.is_active,
        routeStopCount=int(stop_cnt),
        createdAt=st.created_at,
    )


def toggle_station_status(session: Session, station_id: uuid.UUID, is_active: bool) -> AdminStationItem:
    st = session.get(Station, station_id)
    if not st:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "STATION_NOT_FOUND", "message": "Station not found."},
        )
    st.is_active = is_active
    session.commit()
    stop_cnt = session.execute(
        select(func.count(RouteStop.route_stop_id)).where(RouteStop.station_id == station_id)
    ).scalar_one()
    return AdminStationItem(
        stationId=st.station_id,
        stationCode=st.station_code,
        stationName=st.station_name,
        city=st.city,
        state=st.state,
        isActive=st.is_active,
        routeStopCount=int(stop_cnt),
        createdAt=st.created_at,
    )


# ---------------------------------------------------------------------------
# 3. Trains Management
# ---------------------------------------------------------------------------
def _to_train_item(session: Session, t: Train) -> AdminTrainItem:
    days = sorted(
        session.execute(
            select(TrainServiceDay.day_of_week).where(TrainServiceDay.train_id == t.train_id)
        )
        .scalars()
        .all()
    )
    r_cnt = session.execute(
        select(func.count(TrainRoute.route_id)).where(TrainRoute.train_id == t.train_id)
    ).scalar_one()
    c_cnt = session.execute(
        select(func.count(Coach.id)).where(Coach.train_id == t.train_id)
    ).scalar_one()
    return AdminTrainItem(
        trainId=t.train_id,
        trainNumber=t.train_number,
        trainName=t.train_name,
        trainType=t.train_type,
        isActive=t.is_active,
        operatingDays=days,
        routeCount=int(r_cnt),
        coachCount=int(c_cnt),
        createdAt=t.created_at,
    )


def list_trains(session: Session, q: Optional[str] = None) -> List[AdminTrainItem]:
    stmt = select(Train).order_by(Train.train_number.asc())
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Train.train_number.ilike(like), Train.train_name.ilike(like)))
    trains = session.execute(stmt).scalars().all()
    return [_to_train_item(session, t) for t in trains]


def create_train(session: Session, payload: CreateTrainRequest) -> AdminTrainItem:
    dup = session.execute(select(Train).where(Train.train_number == payload.trainNumber)).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_TRAIN_NUMBER",
                "message": f"Train number '{payload.trainNumber}' already exists.",
            },
        )
    tr = Train(
        train_number=payload.trainNumber,
        train_name=payload.trainName,
        train_type=payload.trainType,
        is_active=payload.isActive,
    )
    session.add(tr)
    session.flush()
    for d in payload.operatingDays:
        session.add(TrainServiceDay(train_id=tr.train_id, day_of_week=d))
    session.commit()
    session.refresh(tr)
    return _to_train_item(session, tr)


def update_train(session: Session, train_id: uuid.UUID, payload: UpdateTrainRequest) -> AdminTrainItem:
    tr = session.get(Train, train_id)
    if not tr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "TRAIN_NOT_FOUND", "message": "Train not found."})
    dup = session.execute(
        select(Train).where(Train.train_number == payload.trainNumber, Train.train_id != train_id)
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_TRAIN_NUMBER", "message": f"Train number '{payload.trainNumber}' already exists."},
        )
    tr.train_number = payload.trainNumber
    tr.train_name = payload.trainName
    tr.train_type = payload.trainType
    tr.is_active = payload.isActive

    existing_days = session.execute(
        select(TrainServiceDay).where(TrainServiceDay.train_id == train_id)
    ).scalars().all()
    for row in existing_days:
        session.delete(row)
    session.flush()
    for d in payload.operatingDays:
        session.add(TrainServiceDay(train_id=train_id, day_of_week=d))
    session.commit()
    return _to_train_item(session, tr)


def toggle_train_status(session: Session, train_id: uuid.UUID, is_active: bool) -> AdminTrainItem:
    tr = session.get(Train, train_id)
    if not tr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "TRAIN_NOT_FOUND", "message": "Train not found."})
    tr.is_active = is_active
    session.commit()
    return _to_train_item(session, tr)


def update_service_days(session: Session, train_id: uuid.UUID, days: List[int]) -> AdminTrainItem:
    tr = session.get(Train, train_id)
    if not tr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "TRAIN_NOT_FOUND", "message": "Train not found."})
    for row in session.execute(select(TrainServiceDay).where(TrainServiceDay.train_id == train_id)).scalars().all():
        session.delete(row)
    session.flush()
    for d in days:
        session.add(TrainServiceDay(train_id=train_id, day_of_week=d))
    session.commit()
    return _to_train_item(session, tr)


# ---------------------------------------------------------------------------
# 4. Routes & Intermediate Stops Management
# ---------------------------------------------------------------------------
def _to_route_item(session: Session, route: TrainRoute) -> AdminRouteItem:
    train = session.get(Train, route.train_id)
    assert train is not None
    stop_rows = session.execute(
        select(RouteStop, Station)
        .join(Station, Station.station_id == RouteStop.station_id)
        .where(RouteStop.route_id == route.route_id)
        .order_by(RouteStop.stop_sequence.asc())
    ).all()
    run_cnt = session.execute(
        select(func.count(TrainRun.train_run_id)).where(TrainRun.route_id == route.route_id)
    ).scalar_one()
    return AdminRouteItem(
        routeId=route.route_id,
        trainId=train.train_id,
        trainNumber=train.train_number,
        trainName=train.train_name,
        routeCode=route.route_code,
        effectiveFrom=route.effective_from,
        effectiveUntil=route.effective_until,
        isActive=route.is_active,
        runCount=int(run_cnt),
        stops=[
            AdminRouteStopItem(
                routeStopId=rs.route_stop_id,
                stationId=st.station_id,
                stationCode=st.station_code,
                stationName=st.station_name,
                city=st.city,
                stopSequence=rs.stop_sequence,
                arrivalTime=_fmt_time_opt(rs.arrival_time),
                departureTime=_fmt_time_opt(rs.departure_time),
                arrivalDayOffset=rs.arrival_day_offset,
                departureDayOffset=rs.departure_day_offset,
                distanceFromOrigin=rs.distance_from_origin,
            )
            for rs, st in stop_rows
        ],
    )


def _validate_and_parse_stops(
    session: Session,
    stops: List[RouteStopInput],
) -> List[Tuple[RouteStopInput, Optional[time], Optional[time]]]:
    if len(stops) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ROUTE_TOO_SHORT", "message": "A route must contain at least 2 ordered stops."},
        )

    ordered = sorted(stops, key=lambda s: s.stopSequence)
    seen_seqs = set()
    seen_stations = set()
    parsed: List[Tuple[RouteStopInput, Optional[time], Optional[time]]] = []

    prev_dist = -1
    prev_dep_minutes = -1

    for idx, st_in in enumerate(ordered):
        if st_in.stopSequence in seen_seqs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "DUPLICATE_STOP_SEQUENCE", "message": f"Duplicate stop sequence {st_in.stopSequence}."},
            )
        seen_seqs.add(st_in.stopSequence)

        if st_in.stationId in seen_stations:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "DUPLICATE_STATION_ON_ROUTE", "message": "A station cannot appear twice on the same route."},
            )
        seen_stations.add(st_in.stationId)

        st_obj = session.get(Station, st_in.stationId)
        if not st_obj:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "STATION_NOT_FOUND", "message": f"Station {st_in.stationId} not found."},
            )

        if idx == 0 and st_in.distanceFromOrigin != 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "ORIGIN_DISTANCE_NOT_ZERO", "message": "Origin stop distance from origin must be 0 km."},
            )
        if st_in.distanceFromOrigin <= prev_dist and idx > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_DISTANCE_PROGRESSION",
                    "message": "Cumulative distance must strictly increase along the route.",
                },
            )
        prev_dist = st_in.distanceFromOrigin

        arr_t = _parse_time_opt(st_in.arrivalTime, f"stop #{st_in.stopSequence} arrival")
        dep_t = _parse_time_opt(st_in.departureTime, f"stop #{st_in.stopSequence} departure")

        if idx == 0 and dep_t is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "ORIGIN_DEPARTURE_REQUIRED", "message": "Origin stop requires a departure time."},
            )
        if idx == len(ordered) - 1 and arr_t is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "TERMINAL_ARRIVAL_REQUIRED", "message": "Destination stop requires an arrival time."},
            )
        if 0 < idx < len(ordered) - 1 and (arr_t is None or dep_t is None):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INTERMEDIATE_TIMES_REQUIRED",
                    "message": f"Intermediate stop #{st_in.stopSequence} requires both arrival and departure times.",
                },
            )
        if st_in.arrivalDayOffset > st_in.departureDayOffset:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_DAY_OFFSET", "message": "Arrival day offset cannot exceed departure day offset."},
            )

        arr_mins = (st_in.arrivalDayOffset * 1440 + arr_t.hour * 60 + arr_t.minute) if arr_t else None
        dep_mins = (st_in.departureDayOffset * 1440 + dep_t.hour * 60 + dep_t.minute) if dep_t else None

        if arr_mins is not None and dep_mins is not None and arr_mins > dep_mins:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_STOP_TIMING",
                    "message": f"Stop #{st_in.stopSequence} arrival cannot be later than its departure.",
                },
            )
        if idx > 0 and arr_mins is not None and arr_mins <= prev_dep_minutes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_CHRONOLOGY",
                    "message": f"Stop #{st_in.stopSequence} arrival must occur after previous stop departure.",
                },
            )
        if dep_mins is not None:
            prev_dep_minutes = dep_mins

        parsed.append((st_in, arr_t, dep_t))

    return parsed


def _assert_route_editable(session: Session, route_id: uuid.UUID, confirm_modify_with_runs: bool) -> None:
    run_cnt = session.execute(
        select(func.count(TrainRun.train_run_id)).where(TrainRun.route_id == route_id)
    ).scalar_one()
    if run_cnt > 0 and not confirm_modify_with_runs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROUTE_HAS_EXISTING_RUNS",
                "message": (
                    f"This route already has {run_cnt} generated train run(s). "
                    "Existing dated run snapshots remain preserved; confirm explicitly or create a new route version."
                ),
            },
        )


def list_routes(session: Session, train_id: Optional[uuid.UUID] = None) -> List[AdminRouteItem]:
    stmt = select(TrainRoute).order_by(TrainRoute.created_at.desc())
    if train_id:
        stmt = stmt.where(TrainRoute.train_id == train_id)
    routes = session.execute(stmt).scalars().all()
    return [_to_route_item(session, r) for r in routes]


def create_route(session: Session, payload: CreateRouteRequest) -> AdminRouteItem:
    tr = session.get(Train, payload.trainId)
    if not tr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "TRAIN_NOT_FOUND", "message": "Train not found."})
    if payload.effectiveUntil and payload.effectiveUntil < payload.effectiveFrom:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_DATE_RANGE", "message": "effectiveUntil cannot be earlier than effectiveFrom."},
        )
    dup = session.execute(
        select(TrainRoute).where(TrainRoute.train_id == payload.trainId, TrainRoute.route_code == payload.routeCode)
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_ROUTE_CODE", "message": f"Route code '{payload.routeCode}' already exists for this train."},
        )

    parsed_stops = _validate_and_parse_stops(session, payload.stops)

    route = TrainRoute(
        train_id=payload.trainId,
        route_code=payload.routeCode,
        effective_from=payload.effectiveFrom,
        effective_until=payload.effectiveUntil,
        is_active=payload.isActive,
    )
    session.add(route)
    session.flush()

    for seq_num, (st_in, arr_t, dep_t) in enumerate(parsed_stops, start=1):
        session.add(
            RouteStop(
                route_id=route.route_id,
                station_id=st_in.stationId,
                stop_sequence=seq_num,
                arrival_time=arr_t,
                departure_time=dep_t,
                arrival_day_offset=st_in.arrivalDayOffset,
                departure_day_offset=st_in.departureDayOffset,
                distance_from_origin=st_in.distanceFromOrigin,
            )
        )
    session.commit()
    return _to_route_item(session, route)


def update_route(session: Session, route_id: uuid.UUID, payload: UpdateRouteRequest) -> AdminRouteItem:
    route = session.get(TrainRoute, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_NOT_FOUND", "message": "Route not found."})
    if payload.effectiveUntil and payload.effectiveUntil < payload.effectiveFrom:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_DATE_RANGE", "message": "effectiveUntil cannot precede effectiveFrom."},
        )
    dup = session.execute(
        select(TrainRoute).where(
            TrainRoute.train_id == route.train_id,
            TrainRoute.route_code == payload.routeCode,
            TrainRoute.route_id != route_id,
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_ROUTE_CODE", "message": f"Route code '{payload.routeCode}' already exists on this train."},
        )
    route.route_code = payload.routeCode
    route.effective_from = payload.effectiveFrom
    route.effective_until = payload.effectiveUntil
    route.is_active = payload.isActive
    session.commit()
    return _to_route_item(session, route)


def list_route_stops(session: Session, route_id: uuid.UUID) -> List[AdminRouteStopItem]:
    route = session.get(TrainRoute, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_NOT_FOUND", "message": "Route not found."})
    return _to_route_item(session, route).stops


def save_route_stops(session: Session, route_id: uuid.UUID, payload: SaveRouteStopsRequest) -> AdminRouteItem:
    route = session.get(TrainRoute, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_NOT_FOUND", "message": "Route not found."})
    _assert_route_editable(session, route_id, payload.confirmModifyWithRuns)
    parsed_stops = _validate_and_parse_stops(session, payload.stops)

    existing = session.execute(select(RouteStop).where(RouteStop.route_id == route_id)).scalars().all()
    for rs in existing:
        session.delete(rs)
    session.flush()

    for seq_num, (st_in, arr_t, dep_t) in enumerate(parsed_stops, start=1):
        session.add(
            RouteStop(
                route_id=route_id,
                station_id=st_in.stationId,
                stop_sequence=seq_num,
                arrival_time=arr_t,
                departure_time=dep_t,
                arrival_day_offset=st_in.arrivalDayOffset,
                departure_day_offset=st_in.departureDayOffset,
                distance_from_origin=st_in.distanceFromOrigin,
            )
        )
    session.commit()
    return _to_route_item(session, route)


def add_route_stop(session: Session, route_id: uuid.UUID, payload: CreateRouteStopRequest) -> AdminRouteItem:
    route = session.get(TrainRoute, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_NOT_FOUND", "message": "Route not found."})
    _assert_route_editable(session, route_id, payload.confirmModifyWithRuns)

    current = session.execute(
        select(RouteStop).where(RouteStop.route_id == route_id).order_by(RouteStop.stop_sequence.asc())
    ).scalars().all()
    combined = [
        RouteStopInput(
            stationId=r.station_id,
            stopSequence=r.stop_sequence,
            arrivalTime=_fmt_time_opt(r.arrival_time),
            departureTime=_fmt_time_opt(r.departure_time),
            arrivalDayOffset=r.arrival_day_offset,
            departureDayOffset=r.departure_day_offset,
            distanceFromOrigin=r.distance_from_origin,
        )
        for r in current
    ] + [payload]
    return save_route_stops(
        session,
        route_id,
        SaveRouteStopsRequest(stops=combined, confirmModifyWithRuns=payload.confirmModifyWithRuns),
    )


def update_route_stop(
    session: Session,
    route_id: uuid.UUID,
    stop_id: uuid.UUID,
    payload: UpdateRouteStopRequest,
) -> AdminRouteItem:
    route = session.get(TrainRoute, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_NOT_FOUND", "message": "Route not found."})
    target = session.get(RouteStop, stop_id)
    if not target or target.route_id != route_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_STOP_NOT_FOUND", "message": "Route stop not found."})
    _assert_route_editable(session, route_id, payload.confirmModifyWithRuns)

    current = session.execute(
        select(RouteStop).where(RouteStop.route_id == route_id).order_by(RouteStop.stop_sequence.asc())
    ).scalars().all()
    combined = [
        (
            payload
            if r.route_stop_id == stop_id
            else RouteStopInput(
                stationId=r.station_id,
                stopSequence=r.stop_sequence,
                arrivalTime=_fmt_time_opt(r.arrival_time),
                departureTime=_fmt_time_opt(r.departure_time),
                arrivalDayOffset=r.arrival_day_offset,
                departureDayOffset=r.departure_day_offset,
                distanceFromOrigin=r.distance_from_origin,
            )
        )
        for r in current
    ]
    return save_route_stops(
        session,
        route_id,
        SaveRouteStopsRequest(stops=combined, confirmModifyWithRuns=payload.confirmModifyWithRuns),
    )


def delete_route_stop(
    session: Session,
    route_id: uuid.UUID,
    stop_id: uuid.UUID,
    confirm_modify_with_runs: bool = False,
) -> AdminRouteItem:
    route = session.get(TrainRoute, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_NOT_FOUND", "message": "Route not found."})
    target = session.get(RouteStop, stop_id)
    if not target or target.route_id != route_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_STOP_NOT_FOUND", "message": "Route stop not found."})
    _assert_route_editable(session, route_id, confirm_modify_with_runs)

    remaining = [
        RouteStopInput(
            stationId=r.station_id,
            stopSequence=r.stop_sequence,
            arrivalTime=_fmt_time_opt(r.arrival_time),
            departureTime=_fmt_time_opt(r.departure_time),
            arrivalDayOffset=r.arrival_day_offset,
            departureDayOffset=r.departure_day_offset,
            distanceFromOrigin=r.distance_from_origin,
        )
        for r in session.execute(
            select(RouteStop).where(RouteStop.route_id == route_id).order_by(RouteStop.stop_sequence.asc())
        ).scalars().all()
        if r.route_stop_id != stop_id
    ]
    if len(remaining) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ROUTE_TOO_SHORT", "message": "Cannot remove stop: a route requires at least 2 stops."},
        )
    return save_route_stops(
        session,
        route_id,
        SaveRouteStopsRequest(stops=remaining, confirmModifyWithRuns=confirm_modify_with_runs),
    )


# ---------------------------------------------------------------------------
# 5. Train Schedules / Dated Runs
# ---------------------------------------------------------------------------
def _to_run_item(session: Session, trun: TrainRun) -> AdminTrainRunItem:
    route = session.get(TrainRoute, trun.route_id)
    assert route is not None
    train = session.get(Train, route.train_id)
    assert train is not None
    stop_cnt = session.execute(
        select(func.count(TrainRunStop.run_stop_id)).where(TrainRunStop.train_run_id == trun.train_run_id)
    ).scalar_one()
    rs_cnt = session.execute(
        select(func.count(RunSeat.run_seat_id)).where(RunSeat.train_run_id == trun.train_run_id)
    ).scalar_one()
    bk_cnt = session.execute(
        select(func.count(Booking.booking_id)).where(
            Booking.train_run_id == trun.train_run_id,
            Booking.booking_status.in_(["HELD", "CONFIRMED"]),
        )
    ).scalar_one()
    return AdminTrainRunItem(
        trainRunId=trun.train_run_id,
        routeId=route.route_id,
        routeCode=route.route_code,
        trainId=train.train_id,
        trainNumber=train.train_number,
        trainName=train.train_name,
        serviceDate=trun.service_date,
        status=trun.status,
        stopCount=int(stop_cnt),
        runSeatCount=int(rs_cnt),
        activeBookingCount=int(bk_cnt),
        createdAt=trun.created_at,
    )


def list_schedules(
    session: Session,
    *,
    train_id: Optional[uuid.UUID] = None,
    service_date: Optional[date] = None,
) -> List[AdminTrainRunItem]:
    stmt = (
        select(TrainRun)
        .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
        .order_by(TrainRun.service_date.desc(), TrainRun.created_at.desc())
    )
    if train_id:
        stmt = stmt.where(TrainRoute.train_id == train_id)
    if service_date:
        stmt = stmt.where(TrainRun.service_date == service_date)
    runs = session.execute(stmt.limit(100)).scalars().all()
    return [_to_run_item(session, r) for r in runs]


def generate_schedules(session: Session, payload: GenerateScheduleRequest) -> GenerateScheduleResponse:
    route = session.get(TrainRoute, payload.routeId)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "ROUTE_NOT_FOUND", "message": "Route not found."})
    if not route.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"code": "ROUTE_INACTIVE", "message": "Cannot generate runs for an inactive route."})

    stops_cnt = session.execute(
        select(func.count(RouteStop.route_stop_id)).where(RouteStop.route_id == route.route_id)
    ).scalar_one()
    if stops_cnt < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ROUTE_INCOMPLETE", "message": "Route must have at least 2 stops before generating runs."},
        )

    end_date = payload.endDate or payload.startDate
    if end_date < payload.startDate:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_DATE_RANGE", "message": "End date cannot precede start date."},
        )
    if (end_date - payload.startDate).days > 31:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "DATE_RANGE_TOO_LARGE", "message": "Generate at most 31 days at once."},
        )

    op_days = set(
        session.execute(
            select(TrainServiceDay.day_of_week).where(TrainServiceDay.train_id == route.train_id)
        )
        .scalars()
        .all()
    )

    created_count = 0
    skipped_count = 0
    runs_out: List[AdminTrainRunItem] = []
    cur = payload.startDate
    while cur <= end_date:
        if cur < route.effective_from or (route.effective_until and cur > route.effective_until):
            cur += timedelta(days=1)
            continue
        if payload.respectOperatingDays and op_days and cur.weekday() not in op_days:
            cur += timedelta(days=1)
            continue

        existing = session.execute(
            select(TrainRun).where(TrainRun.route_id == route.route_id, TrainRun.service_date == cur)
        ).scalar_one_or_none()
        if existing:
            skipped_count += 1
            runs_out.append(_to_run_item(session, existing))
        else:
            run = ensure_train_run_for_route_date(session, route, cur)
            created_count += 1
            runs_out.append(_to_run_item(session, run))
        cur += timedelta(days=1)

    session.commit()
    return GenerateScheduleResponse(
        createdCount=created_count,
        skippedExistingCount=skipped_count,
        runs=runs_out,
    )


def cancel_train_run(session: Session, train_run_id: uuid.UUID) -> AdminTrainRunItem:
    trun = session.get(TrainRun, train_run_id)
    if not trun:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "TRAIN_RUN_NOT_FOUND", "message": "Train run not found."})
    active_bk = session.execute(
        select(func.count(Booking.booking_id)).where(
            Booking.train_run_id == train_run_id,
            Booking.booking_status.in_(["HELD", "CONFIRMED"]),
        )
    ).scalar_one()
    if active_bk > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "RUN_HAS_ACTIVE_BOOKINGS",
                "message": f"Cannot cancel run: {active_bk} active HELD/CONFIRMED PNR(s) exist. Cancel bookings first.",
            },
        )
    trun.status = "CANCELLED"
    session.commit()
    return _to_run_item(session, trun)


# ---------------------------------------------------------------------------
# 6. Coaches, Physical Seats & Run-Seat Maintenance
# ---------------------------------------------------------------------------
def _to_coach_item(session: Session, coach: Coach) -> AdminCoachItem:
    train = session.get(Train, coach.train_id)
    cc = session.get(CoachClass, coach.class_id)
    assert train is not None and cc is not None
    seat_cnt = session.execute(select(func.count(Seat.id)).where(Seat.coach_id == coach.id)).scalar_one()
    return AdminCoachItem(
        coachId=coach.id,
        trainId=train.train_id,
        trainNumber=train.train_number,
        trainName=train.train_name,
        classId=cc.class_id,
        classCode=cc.class_code,
        className=cc.class_name,
        coachCode=coach.coach_code,
        coachPosition=coach.coach_position or 1,
        capacity=coach.capacity,
        rows=coach.rows,
        columnsPerRow=coach.columns_per_row,
        layoutPattern=coach.layout_pattern,
        seatCount=int(seat_cnt),
    )


def list_coaches(session: Session, train_id: Optional[uuid.UUID] = None) -> List[AdminCoachItem]:
    stmt = select(Coach).where(Coach.train_id.is_not(None)).order_by(Coach.train_id.asc(), Coach.coach_position.asc())
    if train_id:
        stmt = stmt.where(Coach.train_id == train_id)
    rows = session.execute(stmt).scalars().all()
    return [_to_coach_item(session, c) for c in rows]


def create_coach(session: Session, payload: CreateCoachRequest) -> AdminCoachItem:
    train = session.get(Train, payload.trainId)
    if not train:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "TRAIN_NOT_FOUND", "message": "Train not found."})
    cc = session.execute(select(CoachClass).where(CoachClass.class_code == payload.classCode)).scalar_one_or_none()
    if not cc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "CLASS_NOT_FOUND", "message": f"Class {payload.classCode} not found."})

    dup_code = session.execute(
        select(Coach).where(Coach.train_id == payload.trainId, Coach.coach_code == payload.coachCode)
    ).scalar_one_or_none()
    if dup_code:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_COACH_CODE", "message": f"Coach {payload.coachCode} already exists on this train."},
        )
    dup_pos = session.execute(
        select(Coach).where(Coach.train_id == payload.trainId, Coach.coach_position == payload.coachPosition)
    ).scalar_one_or_none()
    if dup_pos:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_COACH_POSITION", "message": f"Coach position {payload.coachPosition} is already occupied."},
        )

    cap, rows_cnt, cols_cnt, pattern, seat_cfg = CLASS_COACH_DEFAULTS[payload.classCode]
    coach = Coach(
        trip_id=None,
        train_id=payload.trainId,
        class_id=cc.class_id,
        coach_position=payload.coachPosition,
        coach_code=payload.coachCode,
        travel_class=cc.class_code,
        capacity=cap,
        rows=rows_cnt,
        columns_per_row=cols_cnt,
        layout_pattern=pattern,
    )
    session.add(coach)
    session.flush()
    if payload.generateDefaultSeats:
        _build_coach_seats(session, coach, rows=rows_cnt, config=seat_cfg)

    # Also materialize run_seats on any upcoming scheduled train runs for this train
    runs = (
        session.execute(
            select(TrainRun)
            .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
            .where(TrainRoute.train_id == payload.trainId, TrainRun.status.in_(["SCHEDULED", "ACTIVE"]))
        )
        .scalars()
        .all()
    )
    if runs:
        coach_seats = session.execute(select(Seat).where(Seat.coach_id == coach.id)).scalars().all()
        for r in runs:
            for s_obj in coach_seats:
                session.add(RunSeat(train_run_id=r.train_run_id, seat_id=s_obj.id, is_enabled=True))

    session.commit()
    return _to_coach_item(session, coach)


def update_coach(session: Session, coach_id: uuid.UUID, payload: UpdateCoachRequest) -> AdminCoachItem:
    coach = session.get(Coach, coach_id)
    if not coach or coach.train_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "COACH_NOT_FOUND", "message": "Train coach not found."})

    cc = session.execute(select(CoachClass).where(CoachClass.class_code == payload.classCode)).scalar_one_or_none()
    if not cc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "CLASS_NOT_FOUND", "message": "Travel class not found."})

    if cc.class_id != coach.class_id:
        active_allocs = session.execute(
            select(func.count(SeatAllocation.allocation_id))
            .join(RunSeat, RunSeat.run_seat_id == SeatAllocation.run_seat_id)
            .join(Seat, Seat.id == RunSeat.seat_id)
            .where(Seat.coach_id == coach_id, SeatAllocation.status.in_(["HELD", "CONFIRMED"]))
        ).scalar_one()
        if active_allocs > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "COACH_IN_USE", "message": "Cannot change class while seats in this coach have active bookings."},
            )

    dup_code = session.execute(
        select(Coach).where(Coach.train_id == coach.train_id, Coach.coach_code == payload.coachCode, Coach.id != coach_id)
    ).scalar_one_or_none()
    if dup_code:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail={"code": "DUPLICATE_COACH_CODE", "message": "Coach code already exists."})

    dup_pos = session.execute(
        select(Coach).where(Coach.train_id == coach.train_id, Coach.coach_position == payload.coachPosition, Coach.id != coach_id)
    ).scalar_one_or_none()
    if dup_pos:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail={"code": "DUPLICATE_COACH_POSITION", "message": "Coach position already used."})

    coach.coach_code = payload.coachCode
    coach.class_id = cc.class_id
    coach.travel_class = cc.class_code
    coach.coach_position = payload.coachPosition
    session.commit()
    return _to_coach_item(session, coach)


def list_coach_seats(session: Session, coach_id: uuid.UUID) -> List[AdminSeatItem]:
    coach = session.get(Coach, coach_id)
    if not coach:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "COACH_NOT_FOUND", "message": "Coach not found."})
    rows = session.execute(
        select(Seat).where(Seat.coach_id == coach_id).order_by(Seat.row_number.asc(), Seat.column_code.asc())
    ).scalars().all()
    return [
        AdminSeatItem(
            seatId=s.id,
            coachId=s.coach_id,
            seatNumber=s.seat_number,
            rowNumber=s.row_number,
            columnCode=s.column_code,
            berthType=s.berth_type or s.berth_classification,
            berthClassification=s.berth_classification,
            position=s.position or s.berth_classification,
        )
        for s in rows
    ]


def add_seat(session: Session, coach_id: uuid.UUID, payload: CreateSeatRequest) -> AdminSeatItem:
    coach = session.get(Coach, coach_id)
    if not coach or coach.train_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "COACH_NOT_FOUND", "message": "Coach not found."})
    dup = session.execute(
        select(Seat).where(Seat.coach_id == coach_id, Seat.seat_number == payload.seatNumber)
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_SEAT_NUMBER", "message": f"Seat '{payload.seatNumber}' already exists in coach {coach.coach_code}."},
        )
    seat = Seat(
        coach_id=coach_id,
        seat_number=payload.seatNumber,
        row_number=payload.rowNumber,
        column_code=payload.columnCode,
        berth_classification=payload.position,
        berth_type=payload.berthType,
        position=payload.position,
    )
    session.add(seat)
    session.flush()
    coach.capacity += 1
    if payload.rowNumber > coach.rows:
        coach.rows = payload.rowNumber

    # Materialize on existing active/scheduled runs
    runs = (
        session.execute(
            select(TrainRun)
            .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
            .where(TrainRoute.train_id == coach.train_id, TrainRun.status.in_(["SCHEDULED", "ACTIVE"]))
        )
        .scalars()
        .all()
    )
    for r in runs:
        session.add(RunSeat(train_run_id=r.train_run_id, seat_id=seat.id, is_enabled=True))

    session.commit()
    return AdminSeatItem(
        seatId=seat.id,
        coachId=seat.coach_id,
        seatNumber=seat.seat_number,
        rowNumber=seat.row_number,
        columnCode=seat.column_code,
        berthType=seat.berth_type or seat.berth_classification,
        berthClassification=seat.berth_classification,
        position=seat.position or seat.berth_classification,
    )


def update_seat(session: Session, coach_id: uuid.UUID, seat_id: uuid.UUID, payload: UpdateSeatRequest) -> AdminSeatItem:
    seat = session.get(Seat, seat_id)
    if not seat or seat.coach_id != coach_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "SEAT_NOT_FOUND", "message": "Seat not found."})

    active_allocs = session.execute(
        select(func.count(SeatAllocation.allocation_id))
        .join(RunSeat, RunSeat.run_seat_id == SeatAllocation.run_seat_id)
        .where(RunSeat.seat_id == seat_id, SeatAllocation.status.in_(["HELD", "CONFIRMED"]))
    ).scalar_one()
    if active_allocs > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SEAT_IN_USE", "message": "Cannot alter seat configuration while active HELD/CONFIRMED allocations exist."},
        )

    seat.berth_type = payload.berthType
    seat.position = payload.position
    seat.berth_classification = payload.position
    session.commit()
    return AdminSeatItem(
        seatId=seat.id,
        coachId=seat.coach_id,
        seatNumber=seat.seat_number,
        rowNumber=seat.row_number,
        columnCode=seat.column_code,
        berthType=seat.berth_type or seat.berth_classification,
        berthClassification=seat.berth_classification,
        position=seat.position or seat.berth_classification,
    )


def list_run_seats(
    session: Session,
    train_run_id: uuid.UUID,
    coach_id: Optional[uuid.UUID] = None,
) -> List[AdminRunSeatItem]:
    trun = session.get(TrainRun, train_run_id)
    if not trun:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "TRAIN_RUN_NOT_FOUND", "message": "Train run not found."})
    stmt = (
        select(RunSeat, Seat, Coach, CoachClass)
        .join(Seat, Seat.id == RunSeat.seat_id)
        .join(Coach, Coach.id == Seat.coach_id)
        .join(CoachClass, CoachClass.class_id == Coach.class_id)
        .where(RunSeat.train_run_id == train_run_id)
        .order_by(Coach.coach_position.asc(), Seat.row_number.asc(), Seat.column_code.asc())
    )
    if coach_id:
        stmt = stmt.where(Coach.id == coach_id)
    rows = session.execute(stmt).all()

    alloc_counts = dict(
        session.execute(
            select(SeatAllocation.run_seat_id, func.count(SeatAllocation.allocation_id))
            .where(
                SeatAllocation.train_run_id == train_run_id,
                SeatAllocation.status.in_(["HELD", "CONFIRMED"]),
            )
            .group_by(SeatAllocation.run_seat_id)
        ).all()
    )
    return [
        AdminRunSeatItem(
            runSeatId=rs.run_seat_id,
            trainRunId=rs.train_run_id,
            coachCode=c.coach_code,
            classCode=cc.class_code,
            seatNumber=s.seat_number,
            berthType=s.berth_type or s.berth_classification,
            position=s.position or s.berth_classification,
            isEnabled=rs.is_enabled,
            activeAllocationsCount=int(alloc_counts.get(rs.run_seat_id, 0)),
        )
        for rs, s, c, cc in rows
    ]


# ---------------------------------------------------------------------------
# 7. Fare Rules
# ---------------------------------------------------------------------------
def list_fares(session: Session) -> List[AdminFareRuleItem]:
    rows = session.execute(
        select(FareRule, CoachClass)
        .join(CoachClass, CoachClass.class_id == FareRule.class_id)
        .order_by(CoachClass.sort_order.asc(), FareRule.effective_from.desc())
    ).all()
    return [
        AdminFareRuleItem(
            fareRuleId=fr.fare_rule_id,
            classId=cc.class_id,
            classCode=cc.class_code,
            className=cc.class_name,
            baseFare=fr.base_fare,
            farePerKm=fr.fare_per_km,
            reservationCharge=fr.reservation_charge,
            serviceCharge=fr.service_charge,
            effectiveFrom=fr.effective_from,
            effectiveUntil=fr.effective_until,
        )
        for fr, cc in rows
    ]


def update_fare(session: Session, fare_rule_id: uuid.UUID, payload: UpdateFareRuleRequest) -> AdminFareRuleItem:
    fr = session.get(FareRule, fare_rule_id)
    if not fr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "FARE_RULE_NOT_FOUND", "message": "Fare rule not found."})
    if payload.effectiveUntil and payload.effectiveUntil < payload.effectiveFrom:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_DATE_RANGE", "message": "effectiveUntil cannot precede effectiveFrom."},
        )
    fr.base_fare = payload.baseFare
    fr.fare_per_km = payload.farePerKm
    fr.reservation_charge = payload.reservationCharge
    fr.service_charge = payload.serviceCharge
    fr.effective_from = payload.effectiveFrom
    fr.effective_until = payload.effectiveUntil
    session.commit()
    cc = session.get(CoachClass, fr.class_id)
    assert cc is not None
    return AdminFareRuleItem(
        fareRuleId=fr.fare_rule_id,
        classId=cc.class_id,
        classCode=cc.class_code,
        className=cc.class_name,
        baseFare=fr.base_fare,
        farePerKm=fr.fare_per_km,
        reservationCharge=fr.reservation_charge,
        serviceCharge=fr.service_charge,
        effectiveFrom=fr.effective_from,
        effectiveUntil=fr.effective_until,
    )


# ---------------------------------------------------------------------------
# 8. Admin Bookings Search
# ---------------------------------------------------------------------------
def list_admin_bookings(
    session: Session,
    *,
    pnr: Optional[str] = None,
    train_number: Optional[str] = None,
    service_date: Optional[date] = None,
    booking_status: Optional[str] = None,
):
    stmt = (
        select(Booking)
        .join(TrainRun, TrainRun.train_run_id == Booking.train_run_id)
        .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
        .join(Train, Train.train_id == TrainRoute.train_id)
        .order_by(Booking.created_at.desc())
    )
    if pnr and pnr.strip():
        stmt = stmt.where(Booking.pnr.ilike(f"%{pnr.strip()}%"))
    if train_number and train_number.strip():
        stmt = stmt.where(Train.train_number == train_number.strip().upper())
    if service_date:
        stmt = stmt.where(TrainRun.service_date == service_date)
    if booking_status and booking_status.upper() != "ALL":
        stmt = stmt.where(Booking.booking_status == booking_status.upper())
    rows = session.execute(stmt.limit(100)).scalars().all()
    return [build_booking_detail_response(session, b) for b in rows]
