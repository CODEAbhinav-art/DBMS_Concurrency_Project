"""
Train Run & Run-Seat Materialization Service.

Generates dated TrainRun occurrences, TrainRunStop timetable snapshots (correctly
handling overnight arrival/departure day offsets in Asia/Kolkata), and RunSeat inventory
records from master route and coach definitions.
"""
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models.coach import Coach
from app.db.models.train import RouteStop, Train, TrainRoute
from app.db.models.train_run import RunSeat, TrainRun, TrainRunStop

IST = ZoneInfo("Asia/Kolkata")


def _combine_ist(service_date: date, day_offset: int, t) -> Optional[datetime]:
    if t is None:
        return None
    target_date = service_date + timedelta(days=day_offset)
    return datetime.combine(target_date, t, tzinfo=IST)


def ensure_train_run_for_route_date(
    session: Session,
    route: TrainRoute,
    service_date: date,
    *,
    status: str = "SCHEDULED",
) -> TrainRun:
    """
    Idempotently materialize a TrainRun, its TrainRunStops, and its RunSeats
    for the given (route, service_date). Safe to call repeatedly during seeding
    or scheduled run generation.
    """
    existing = (
        session.execute(
            select(TrainRun)
            .where(
                TrainRun.route_id == route.route_id,
                TrainRun.service_date == service_date,
            )
            .options(selectinload(TrainRun.stops))
        )
        .scalar_one_or_none()
    )
    if existing:
        train_run = existing
    else:
        train_run = TrainRun(
            route_id=route.route_id,
            service_date=service_date,
            status=status,
        )
        session.add(train_run)
        session.flush()

    # Ensure stops exist
    if not existing or len(existing.stops) == 0:
        route_stops = (
            session.execute(
                select(RouteStop)
                .where(RouteStop.route_id == route.route_id)
                .order_by(RouteStop.stop_sequence.asc())
            )
            .scalars()
            .all()
        )
        for rs in route_stops:
            session.add(
                TrainRunStop(
                    train_run_id=train_run.train_run_id,
                    station_id=rs.station_id,
                    stop_sequence=rs.stop_sequence,
                    arrival_at=_combine_ist(service_date, rs.arrival_day_offset, rs.arrival_time),
                    departure_at=_combine_ist(service_date, rs.departure_day_offset, rs.departure_time),
                    distance_from_origin=rs.distance_from_origin,
                )
            )
        session.flush()

    # Materialize run_seats for all physical seats on the train
    coaches = (
        session.execute(
            select(Coach)
            .where(Coach.train_id == route.train_id)
            .options(selectinload(Coach.seats))
            .order_by(Coach.coach_position.asc())
        )
        .scalars()
        .all()
    )
    existing_seat_ids = set(
        session.execute(
            select(RunSeat.seat_id).where(RunSeat.train_run_id == train_run.train_run_id)
        )
        .scalars()
        .all()
    )
    for coach in coaches:
        for seat in coach.seats:
            if seat.id not in existing_seat_ids:
                session.add(
                    RunSeat(
                        train_run_id=train_run.train_run_id,
                        seat_id=seat.id,
                        is_enabled=True,
                    )
                )
    session.flush()
    return train_run


def generate_runs_for_date_range(
    session: Session,
    start_date: date,
    days: int,
) -> list[TrainRun]:
    """Generate dated runs for all active trains on operating weekdays in [start_date, start_date + days)."""
    trains = (
        session.execute(
            select(Train)
            .where(Train.is_active.is_(True))
            .options(selectinload(Train.routes), selectinload(Train.service_days))
        )
        .scalars()
        .all()
    )
    created_or_verified: list[TrainRun] = []
    for train in trains:
        operating_weekdays = {sd.day_of_week for sd in train.service_days}
        for offset in range(days):
            target_date = start_date + timedelta(days=offset)
            if operating_weekdays and target_date.weekday() not in operating_weekdays:
                continue
            active_route = next(
                (
                    r
                    for r in train.routes
                    if r.is_active
                    and r.effective_from <= target_date
                    and (r.effective_until is None or target_date <= r.effective_until)
                ),
                None,
            )
            if active_route:
                run = ensure_train_run_for_route_date(session, active_route, target_date)
                created_or_verified.append(run)
    return created_or_verified
