"""
Route-Based Train Search & Segment-Level Availability Service.

Implements:
- Dynamic origin-destination matching over ordered train_run_stops.
- Asia/Kolkata boarding date filtering (correctly supporting overnight trains).
- Segment-level seat occupancy evaluation via half-open interval overlap:
    existing.from_stop_sequence < requested.to_stop_sequence
    AND requested.from_stop_sequence < existing.to_stop_sequence
"""
from collections import defaultdict
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple
import uuid
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session, aliased

from app.db.models.booking import SeatAllocation
from app.db.models.coach import Coach
from app.db.models.coach_class import CoachClass
from app.db.models.seat import Seat
from app.db.models.station import Station
from app.db.models.train import Train, TrainRoute
from app.db.models.train_run import RunSeat, TrainRun, TrainRunStop
from app.schemas.railway import (
    ClassAvailabilitySummary,
    CoachClassResponse,
    FareBreakdownResponse,
    OccupiedSegmentSummary,
    RouteStopDetail,
    RunAvailabilityResponse,
    SegmentCoachSummary,
    SegmentSeatItem,
    StationResponse,
    TrainRunRouteResponse,
    TrainSearchResultItem,
)
from app.services.railway_pricing import calculate_route_fare

IST = ZoneInfo("Asia/Kolkata")


def list_stations(session: Session) -> List[StationResponse]:
    rows = (
        session.execute(
            select(Station).where(Station.is_active.is_(True)).order_by(Station.station_code.asc())
        )
        .scalars()
        .all()
    )
    return [
        StationResponse(
            stationId=s.station_id,
            stationCode=s.station_code,
            stationName=s.station_name,
            city=s.city,
            state=s.state,
        )
        for s in rows
    ]


def list_coach_classes(session: Session) -> List[CoachClassResponse]:
    rows = (
        session.execute(select(CoachClass).order_by(CoachClass.sort_order.asc()))
        .scalars()
        .all()
    )
    return [
        CoachClassResponse(classId=c.class_id, classCode=c.class_code, className=c.class_name)
        for c in rows
    ]


def _resolve_segment_stops(
    session: Session,
    train_run_id: uuid.UUID,
    from_code: str,
    to_code: str,
) -> Tuple[TrainRun, Train, TrainRunStop, Station, TrainRunStop, Station]:
    from_code_u = from_code.strip().upper()
    to_code_u = to_code.strip().upper()
    if from_code_u == to_code_u:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "IDENTICAL_STATIONS",
                "message": "Origin and destination stations must differ.",
            },
        )

    run_row = session.execute(
        select(TrainRun, Train)
        .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
        .join(Train, Train.train_id == TrainRoute.train_id)
        .where(TrainRun.train_run_id == train_run_id)
    ).first()
    if not run_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TRAIN_RUN_NOT_FOUND", "message": "Requested train run does not exist."},
        )
    train_run, train = run_row

    from_st = session.execute(select(Station).where(Station.station_code == from_code_u)).scalar_one_or_none()
    to_st = session.execute(select(Station).where(Station.station_code == to_code_u)).scalar_one_or_none()
    if not from_st or not to_st:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "STATION_NOT_FOUND", "message": "Origin or destination station code not found."},
        )

    from_stop = session.execute(
        select(TrainRunStop).where(
            TrainRunStop.train_run_id == train_run_id,
            TrainRunStop.station_id == from_st.station_id,
        )
    ).scalar_one_or_none()
    to_stop = session.execute(
        select(TrainRunStop).where(
            TrainRunStop.train_run_id == train_run_id,
            TrainRunStop.station_id == to_st.station_id,
        )
    ).scalar_one_or_none()

    if not from_stop or not to_stop:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "STATIONS_NOT_ON_ROUTE",
                "message": f"Train {train.train_number} does not serve both {from_code_u} and {to_code_u}.",
            },
        )
    if from_stop.stop_sequence >= to_stop.stop_sequence:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_STOP_DIRECTION",
                "message": (
                    f"Cannot travel from {from_code_u} (stop #{from_stop.stop_sequence}) "
                    f"to {to_code_u} (stop #{to_stop.stop_sequence}); direction must strictly advance."
                ),
            },
        )
    return train_run, train, from_stop, from_st, to_stop, to_st


def _get_active_segment_allocations(
    session: Session,
    *,
    train_run_id: uuid.UUID,
    from_seq: int,
    to_seq: int,
    now: datetime,
) -> Tuple[Dict[uuid.UUID, str], Dict[uuid.UUID, List[OccupiedSegmentSummary]]]:
    """
    Evaluate overlapping HELD/CONFIRMED allocations on a train run using half-open [from, to) logic.
    Also retrieves all active segment labels on each run_seat so the UI can clearly display
    why a seat is reusable or occupied.
    Note: holds whose expires_at <= now are still visible in DB until expired, but treated
    truthfully as HELD until expiry worker transitions them (and booking lazily expires overdue holds).
    """
    rows = session.execute(
        select(SeatAllocation)
        .where(
            SeatAllocation.train_run_id == train_run_id,
            SeatAllocation.status.in_(["HELD", "CONFIRMED"]),
        )
    ).scalars().all()

    stops_by_seq = {
        rs.stop_sequence: st.station_code
        for rs, st in session.execute(
            select(TrainRunStop, Station)
            .join(Station, Station.station_id == TrainRunStop.station_id)
            .where(TrainRunStop.train_run_id == train_run_id)
        ).all()
    }

    overlapping_status: Dict[uuid.UUID, str] = {}
    all_segments_by_seat: Dict[uuid.UUID, List[OccupiedSegmentSummary]] = defaultdict(list)

    for alloc in rows:
        # Collect visible active allocations for educational segment provenance
        all_segments_by_seat[alloc.run_seat_id].append(
            OccupiedSegmentSummary(
                fromStopSequence=alloc.from_stop_sequence,
                toStopSequence=alloc.to_stop_sequence,
                fromStationCode=stops_by_seq.get(alloc.from_stop_sequence, f"#{alloc.from_stop_sequence}"),
                toStationCode=stops_by_seq.get(alloc.to_stop_sequence, f"#{alloc.to_stop_sequence}"),
                status=alloc.status,
            )
        )
        # Half-open interval overlap check: [existing.from, existing.to) vs [req_from, req_to)
        if alloc.from_stop_sequence < to_seq and from_seq < alloc.to_stop_sequence:
            # Ignore holds only if already physically expired? No—DB exclusion still guards until EXPIRED,
            # wait: if expires_at <= now it is overdue HELD and will be lazily expired upon booking,
            # while reflecting HELD accurately until the worker clears it (or lazy expiry runs).
            if alloc.status == "CONFIRMED":
                overlapping_status[alloc.run_seat_id] = "BOOKED"
            elif overlapping_status.get(alloc.run_seat_id) != "BOOKED":
                overlapping_status[alloc.run_seat_id] = "HELD"

    return overlapping_status, all_segments_by_seat


def _compute_run_class_summaries(
    session: Session,
    *,
    train_run: TrainRun,
    train: Train,
    from_seq: int,
    to_seq: int,
    distance_km: int,
    class_filter: Optional[str],
    now: datetime,
) -> List[ClassAvailabilitySummary]:
    # Query coaches & run seats for this train + run
    stmt = (
        select(CoachClass, Coach, RunSeat)
        .join(Coach, Coach.class_id == CoachClass.class_id)
        .join(Seat, Seat.coach_id == Coach.id)
        .join(RunSeat, and_(RunSeat.seat_id == Seat.id, RunSeat.train_run_id == train_run.train_run_id))
        .where(Coach.train_id == train.train_id)
        .order_by(CoachClass.sort_order.asc())
    )
    if class_filter:
        stmt = stmt.where(CoachClass.class_code == class_filter.strip().upper())

    seat_rows = session.execute(stmt).all()
    if not seat_rows:
        return []

    overlapping_status, _ = _get_active_segment_allocations(
        session,
        train_run_id=train_run.train_run_id,
        from_seq=from_seq,
        to_seq=to_seq,
        now=now,
    )

    counts: Dict[uuid.UUID, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "avail": 0, "held": 0, "confirmed": 0}
    )
    class_meta: Dict[uuid.UUID, CoachClass] = {}

    for cc, _coach, run_seat in seat_rows:
        class_meta[cc.class_id] = cc
        counts[cc.class_id]["total"] += 1
        if not run_seat.is_enabled:
            continue
        seg_st = overlapping_status.get(run_seat.run_seat_id, "AVAILABLE")
        if seg_st == "BOOKED":
            counts[cc.class_id]["confirmed"] += 1
        elif seg_st == "HELD":
            counts[cc.class_id]["held"] += 1
        else:
            counts[cc.class_id]["avail"] += 1

    summaries: List[ClassAvailabilitySummary] = []
    for cc in sorted(class_meta.values(), key=lambda c: c.sort_order):
        quote = calculate_route_fare(
            session,
            class_id=cc.class_id,
            distance_km=distance_km,
            passenger_count=1,
            on_date=train_run.service_date,
        )
        c_stat = counts[cc.class_id]
        summaries.append(
            ClassAvailabilitySummary(
                classCode=cc.class_code,
                className=cc.class_name,
                totalSeats=c_stat["total"],
                availableSeats=c_stat["avail"],
                heldSeats=c_stat["held"],
                confirmedSeats=c_stat["confirmed"],
                startingFare=quote.per_passenger_fare,
            )
        )
    return summaries


def search_trains(
    session: Session,
    *,
    from_code: str,
    to_code: str,
    journey_date: date,
    travel_class: Optional[str] = None,
) -> List[TrainSearchResultItem]:
    from_code_u = from_code.strip().upper()
    to_code_u = to_code.strip().upper()
    if from_code_u == to_code_u:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "IDENTICAL_STATIONS",
                "message": "Source and destination stations cannot be the same.",
            },
        )

    from_st = session.execute(select(Station).where(Station.station_code == from_code_u)).scalar_one_or_none()
    to_st = session.execute(select(Station).where(Station.station_code == to_code_u)).scalar_one_or_none()
    if not from_st or not to_st:
        return []

    stop_from = aliased(TrainRunStop)
    stop_to = aliased(TrainRunStop)

    now = session.execute(text("SELECT clock_timestamp()")).scalar_one()

    candidates = session.execute(
        select(TrainRun, Train, stop_from, stop_to)
        .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
        .join(Train, Train.train_id == TrainRoute.train_id)
        .join(stop_from, stop_from.train_run_id == TrainRun.train_run_id)
        .join(stop_to, stop_to.train_run_id == TrainRun.train_run_id)
        .where(
            Train.is_active.is_(True),
            TrainRun.status.in_(["SCHEDULED", "ACTIVE"]),
            stop_from.station_id == from_st.station_id,
            stop_to.station_id == to_st.station_id,
            stop_from.stop_sequence < stop_to.stop_sequence,
            stop_from.departure_at.is_not(None),
            stop_to.arrival_at.is_not(None),
        )
        .order_by(stop_from.departure_at.asc(), Train.train_number.asc())
    ).all()

    results: List[TrainSearchResultItem] = []
    for train_run, train, rs_from, rs_to in candidates:
        # Filter strictly by boarding date in Asia/Kolkata
        dep_ist = rs_from.departure_at.astimezone(IST)
        if dep_ist.date() != journey_date:
            continue

        arr_ist = rs_to.arrival_at.astimezone(IST)
        duration_minutes = int((rs_to.arrival_at - rs_from.departure_at).total_seconds() // 60)
        distance_km = rs_to.distance_from_origin - rs_from.distance_from_origin

        class_summaries = _compute_run_class_summaries(
            session,
            train_run=train_run,
            train=train,
            from_seq=rs_from.stop_sequence,
            to_seq=rs_to.stop_sequence,
            distance_km=distance_km,
            class_filter=travel_class,
            now=now,
        )
        if not class_summaries:
            continue

        results.append(
            TrainSearchResultItem(
                trainRunId=train_run.train_run_id,
                trainNumber=train.train_number,
                trainName=train.train_name,
                trainType=train.train_type,
                serviceDate=train_run.service_date,
                status=train_run.status,
                fromStationCode=from_st.station_code,
                fromStationName=from_st.station_name,
                fromStopSequence=rs_from.stop_sequence,
                departureAt=dep_ist,
                toStationCode=to_st.station_code,
                toStationName=to_st.station_name,
                toStopSequence=rs_to.stop_sequence,
                arrivalAt=arr_ist,
                durationMinutes=duration_minutes,
                distanceKm=distance_km,
                classes=class_summaries,
            )
        )

    return results


def get_train_run_route(
    session: Session,
    *,
    train_run_id: uuid.UUID,
    from_code: Optional[str] = None,
    to_code: Optional[str] = None,
) -> TrainRunRouteResponse:
    run_row = session.execute(
        select(TrainRun, Train)
        .join(TrainRoute, TrainRoute.route_id == TrainRun.route_id)
        .join(Train, Train.train_id == TrainRoute.train_id)
        .where(TrainRun.train_run_id == train_run_id)
    ).first()
    if not run_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TRAIN_RUN_NOT_FOUND", "message": "Requested train run does not exist."},
        )
    train_run, train = run_row

    stops_rows = session.execute(
        select(TrainRunStop, Station)
        .join(Station, Station.station_id == TrainRunStop.station_id)
        .where(TrainRunStop.train_run_id == train_run_id)
        .order_by(TrainRunStop.stop_sequence.asc())
    ).all()

    f_code = from_code.strip().upper() if from_code else None
    t_code = to_code.strip().upper() if to_code else None
    origin_date = train_run.service_date

    stops: List[RouteStopDetail] = []
    for rs, st in stops_rows:
        ref_dt = rs.departure_at or rs.arrival_at
        day_num = 1
        if ref_dt:
            day_num = (ref_dt.astimezone(IST).date() - origin_date).days + 1
        stops.append(
            RouteStopDetail(
                stopSequence=rs.stop_sequence,
                stationCode=st.station_code,
                stationName=st.station_name,
                city=st.city,
                state=st.state,
                arrivalAt=rs.arrival_at.astimezone(IST) if rs.arrival_at else None,
                departureAt=rs.departure_at.astimezone(IST) if rs.departure_at else None,
                dayNumber=max(1, day_num),
                distanceFromOrigin=rs.distance_from_origin,
                isBoardingStop=(f_code == st.station_code),
                isAlightingStop=(t_code == st.station_code),
            )
        )

    return TrainRunRouteResponse(
        trainRunId=train_run.train_run_id,
        trainNumber=train.train_number,
        trainName=train.train_name,
        trainType=train.train_type,
        serviceDate=train_run.service_date,
        status=train_run.status,
        stops=stops,
    )


def get_run_availability(
    session: Session,
    *,
    train_run_id: uuid.UUID,
    from_code: str,
    to_code: str,
    class_code: str,
    passenger_count: int = 1,
    include_seats: bool = True,
) -> RunAvailabilityResponse:
    train_run, train, from_stop, from_st, to_stop, to_st = _resolve_segment_stops(
        session, train_run_id, from_code, to_code
    )
    class_code_u = class_code.strip().upper()
    coach_class = session.execute(
        select(CoachClass).where(CoachClass.class_code == class_code_u)
    ).scalar_one_or_none()
    if not coach_class:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CLASS_NOT_FOUND", "message": f"Travel class '{class_code_u}' not found."},
        )

    distance_km = to_stop.distance_from_origin - from_stop.distance_from_origin
    quote = calculate_route_fare(
        session,
        class_id=coach_class.class_id,
        distance_km=distance_km,
        passenger_count=max(1, passenger_count),
        on_date=train_run.service_date,
    )

    coaches = (
        session.execute(
            select(Coach)
            .where(Coach.train_id == train.train_id, Coach.class_id == coach_class.class_id)
            .order_by(Coach.coach_position.asc())
        )
        .scalars()
        .all()
    )
    if not coaches:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "CLASS_NOT_ON_TRAIN",
                "message": f"Train {train.train_number} does not operate {class_code_u} coaches.",
            },
        )

    now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    overlapping_status, segments_map = _get_active_segment_allocations(
        session,
        train_run_id=train_run_id,
        from_seq=from_stop.stop_sequence,
        to_seq=to_stop.stop_sequence,
        now=now,
    )

    coach_ids = [c.id for c in coaches]
    seat_rows = session.execute(
        select(Seat, RunSeat)
        .join(RunSeat, and_(RunSeat.seat_id == Seat.id, RunSeat.train_run_id == train_run_id))
        .where(Seat.coach_id.in_(coach_ids))
        .order_by(Seat.row_number.asc(), Seat.column_code.asc())
    ).all()

    seats_by_coach: Dict[uuid.UUID, List[Tuple[Seat, RunSeat]]] = defaultdict(list)
    for seat, run_seat in seat_rows:
        seats_by_coach[seat.coach_id].append((seat, run_seat))

    total_all = avail_all = held_all = conf_all = dis_all = 0
    coach_summaries: List[SegmentCoachSummary] = []

    for coach in coaches:
        c_avail = c_held = c_conf = c_dis = 0
        seat_items: List[SegmentSeatItem] = []

        for seat, run_seat in seats_by_coach.get(coach.id, []):
            total_all += 1
            if not run_seat.is_enabled:
                seg_status = "DISABLED"
                c_dis += 1
                dis_all += 1
            else:
                seg_status = overlapping_status.get(run_seat.run_seat_id, "AVAILABLE")
                if seg_status == "BOOKED":
                    c_conf += 1
                    conf_all += 1
                elif seg_status == "HELD":
                    c_held += 1
                    held_all += 1
                else:
                    c_avail += 1
                    avail_all += 1

            if include_seats:
                seat_items.append(
                    SegmentSeatItem(
                        runSeatId=run_seat.run_seat_id,
                        seatId=seat.id,
                        seatNumber=seat.seat_number,
                        coachCode=coach.coach_code,
                        rowNumber=seat.row_number,
                        columnCode=seat.column_code,
                        berthType=seat.berth_type or seat.berth_classification,
                        berthClassification=seat.berth_classification,
                        position=seat.position or seat.berth_classification,
                        isEnabled=run_seat.is_enabled,
                        segmentStatus=seg_status,
                        occupiedSegments=segments_map.get(run_seat.run_seat_id, []),
                    )
                )

        coach_summaries.append(
            SegmentCoachSummary(
                coachId=coach.id,
                coachCode=coach.coach_code,
                classCode=coach_class.class_code,
                coachPosition=coach.coach_position or 1,
                capacity=coach.capacity,
                rows=coach.rows,
                columnsPerRow=coach.columns_per_row,
                layoutPattern=coach.layout_pattern,
                availableSeats=c_avail,
                heldSeats=c_held,
                confirmedSeats=c_conf,
                disabledSeats=c_dis,
                seats=seat_items,
            )
        )

    dep_ist = from_stop.departure_at.astimezone(IST)
    arr_ist = to_stop.arrival_at.astimezone(IST)
    duration_minutes = int((to_stop.arrival_at - from_stop.departure_at).total_seconds() // 60)

    return RunAvailabilityResponse(
        trainRunId=train_run.train_run_id,
        trainNumber=train.train_number,
        trainName=train.train_name,
        serviceDate=train_run.service_date,
        fromStationCode=from_st.station_code,
        fromStationName=from_st.station_name,
        toStationCode=to_st.station_code,
        toStationName=to_st.station_name,
        fromStopSequence=from_stop.stop_sequence,
        toStopSequence=to_stop.stop_sequence,
        departureAt=dep_ist,
        arrivalAt=arr_ist,
        durationMinutes=duration_minutes,
        distanceKm=distance_km,
        classCode=coach_class.class_code,
        className=coach_class.class_name,
        totalSeats=total_all,
        availableSeats=avail_all,
        heldSeats=held_all,
        confirmedSeats=conf_all,
        disabledSeats=dis_all,
        fare=FareBreakdownResponse(
            distanceKm=quote.distance_km,
            classCode=quote.class_code,
            className=quote.class_name,
            baseFare=quote.base_fare,
            farePerKm=quote.fare_per_km,
            distanceCharge=quote.distance_charge,
            reservationCharge=quote.reservation_charge,
            serviceCharge=quote.service_charge,
            perPassengerFare=quote.per_passenger_fare,
            passengerCount=quote.passenger_count,
            totalAmount=quote.total_amount,
            currency=quote.currency,
        ),
        coaches=coach_summaries,
    )
