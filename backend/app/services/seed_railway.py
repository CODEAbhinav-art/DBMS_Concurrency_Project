"""
Reusable Railway Master Data, Coach/Seat Factory, Fare Rules, and Route-Run Seeder.

Populates illustrative IRCTC-inspired Indian Railway corridors cleanly and idempotently
without touching legacy reservations tables. Includes the canonical segment-sharing demo:
  Train 12951 (NDLS -> KOTA -> RTM -> BRC -> ST -> MMCT) on Coach B1, Seat 25 (B1-25).
"""
from datetime import date, time, timedelta
from decimal import Decimal
from typing import Dict, List, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.coach import Coach
from app.db.models.coach_class import CoachClass, FareRule
from app.db.models.seat import Seat
from app.db.models.station import Station
from app.db.models.train import RouteStop, Train, TrainRoute, TrainServiceDay
from app.db.models.train_run import TrainRun
from app.services.route_run_service import ensure_train_run_for_route_date

# 6-column bay seat template mapped into SeatGrid (cols A-F):
# Col A: Lower / Window, Col B: Middle-or-Upper / Aisle, Col C: Lower / Aisle,
# Col D: Upper / Window, Col E: Side Lower, Col F: Side Upper
BAY_6_CONFIG = [
    ("A", "LOWER", "WINDOW", "WINDOW"),
    ("B", "UPPER", "AISLE", "AISLE"),
    ("C", "LOWER", "AISLE", "AISLE"),
    ("D", "UPPER", "WINDOW", "WINDOW"),
    ("E", "SIDE_LOWER", "SIDE_LOWER", "SIDE_LOWER"),
    ("F", "SIDE_UPPER", "SIDE_UPPER", "SIDE_UPPER"),
]

FIRST_AC_4_CONFIG = [
    ("A", "LOWER", "WINDOW", "WINDOW"),
    ("B", "UPPER", "AISLE", "AISLE"),
    ("C", "LOWER", "AISLE", "AISLE"),
    ("D", "UPPER", "WINDOW", "WINDOW"),
]

CHAIR_CAR_4_CONFIG = [
    ("A", "CHAIR", "WINDOW", "WINDOW"),
    ("B", "CHAIR", "AISLE", "AISLE"),
    ("C", "CHAIR", "AISLE", "AISLE"),
    ("D", "CHAIR", "WINDOW", "WINDOW"),
]


def _build_coach_seats(
    session: Session,
    coach: Coach,
    *,
    rows: int,
    config: List[Tuple[str, str, str, str]],
) -> None:
    existing_nums = set(
        session.execute(select(Seat.seat_number).where(Seat.coach_id == coach.id)).scalars().all()
    )
    seq = 1
    for r in range(1, rows + 1):
        for col_code, berth_type, position, berth_cls in config:
            seat_num = str(seq)
            seq += 1
            if seat_num in existing_nums:
                continue
            session.add(
                Seat(
                    coach_id=coach.id,
                    seat_number=seat_num,
                    row_number=r,
                    column_code=col_code,
                    berth_classification=berth_cls,
                    berth_type=berth_type,
                    position=position,
                )
            )
    session.flush()


def seed_railway_master_and_runs(
    session: Session,
    *,
    run_dates: List[date] | None = None,
) -> Dict[str, object]:
    """
    Seed illustrative Indian Railway stations, classes, fare rules, trains, routes,
    service days, physical coaches/seats, and dated train runs.
    """
    # 1. Stations
    stations_spec = [
        ("NDLS", "New Delhi Railway Station", "New Delhi", "Delhi"),
        ("NZM", "Hazrat Nizamuddin", "New Delhi", "Delhi"),
        ("MTJ", "Mathura Junction", "Mathura", "Uttar Pradesh"),
        ("KOTA", "Kota Junction", "Kota", "Rajasthan"),
        ("RTM", "Ratlam Junction", "Ratlam", "Madhya Pradesh"),
        ("BRC", "Vadodara Junction", "Vadodara", "Gujarat"),
        ("ST", "Surat", "Surat", "Gujarat"),
        ("BVI", "Borivali", "Mumbai", "Maharashtra"),
        ("MMCT", "Mumbai Central", "Mumbai", "Maharashtra"),
        ("CNB", "Kanpur Central", "Kanpur", "Uttar Pradesh"),
        ("PRYJ", "Prayagraj Junction", "Prayagraj", "Uttar Pradesh"),
        ("HWH", "Howrah Junction", "Kolkata", "West Bengal"),
    ]
    stations_by_code: Dict[str, Station] = {}
    for code, name, city, state in stations_spec:
        st = session.execute(select(Station).where(Station.station_code == code)).scalar_one_or_none()
        if not st:
            st = Station(station_code=code, station_name=name, city=city, state=state, is_active=True)
            session.add(st)
            session.flush()
        stations_by_code[code] = st

    # 2. Coach classes & Fare rules
    classes_spec = [
        ("1A", "First AC", 1, Decimal("650.00"), Decimal("3.1000"), Decimal("60.00"), Decimal("120.00")),
        ("2A", "AC 2 Tier", 2, Decimal("320.00"), Decimal("1.8500"), Decimal("50.00"), Decimal("100.00")),
        ("3A", "AC 3 Tier", 3, Decimal("210.00"), Decimal("1.3000"), Decimal("40.00"), Decimal("80.00")),
        ("SL", "Sleeper", 4, Decimal("90.00"), Decimal("0.5500"), Decimal("20.00"), Decimal("30.00")),
        ("CC", "AC Chair Car", 5, Decimal("160.00"), Decimal("1.1000"), Decimal("40.00"), Decimal("60.00")),
        ("2S", "Second Sitting", 6, Decimal("50.00"), Decimal("0.3800"), Decimal("15.00"), Decimal("20.00")),
    ]
    classes_by_code: Dict[str, CoachClass] = {}
    eff_date = date(2026, 1, 1)
    for code, name, sort_order, base_f, per_km, res_c, svc_c in classes_spec:
        cc = session.execute(select(CoachClass).where(CoachClass.class_code == code)).scalar_one_or_none()
        if not cc:
            cc = CoachClass(class_code=code, class_name=name, sort_order=sort_order)
            session.add(cc)
            session.flush()
        classes_by_code[code] = cc

        fr = session.execute(
            select(FareRule).where(FareRule.class_id == cc.class_id, FareRule.effective_from == eff_date)
        ).scalar_one_or_none()
        if not fr:
            session.add(
                FareRule(
                    class_id=cc.class_id,
                    base_fare=base_f,
                    fare_per_km=per_km,
                    reservation_charge=res_c,
                    service_charge=svc_c,
                    effective_from=eff_date,
                    effective_until=None,
                )
            )
    session.flush()

    # 3. Trains, routes, stops, operating days, coaches
    trains_spec = [
        {
            "train_number": "12951",
            "train_name": "Mumbai Rajdhani Express",
            "train_type": "RAJDHANI",
            "route_code": "12951-UP-2026",
            "days": [0, 1, 2, 3, 4, 5, 6],
            "stops": [
                # (seq, code, arr, dep, arr_off, dep_off, dist_km)
                (1, "NDLS", None, time(16, 55), 0, 0, 0),
                (2, "KOTA", time(21, 30), time(21, 40), 0, 0, 465),
                (3, "RTM", time(0, 55), time(1, 5), 1, 1, 731),
                (4, "BRC", time(4, 30), time(4, 40), 1, 1, 992),
                (5, "ST", time(6, 10), time(6, 15), 1, 1, 1121),
                (6, "MMCT", time(8, 35), None, 1, 1, 1384),
            ],
            "coaches": [
                ("A1", "1A", 1, 24, 6, 4, "2-aisle-2", FIRST_AC_4_CONFIG),
                ("B1", "2A", 2, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
                ("B2", "2A", 3, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
                ("M1", "3A", 4, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
            ],
        },
        {
            "train_number": "12953",
            "train_name": "August Kranti Rajdhani Express",
            "train_type": "RAJDHANI",
            "route_code": "12953-UP-2026",
            "days": [0, 1, 2, 3, 4, 5, 6],
            "stops": [
                (1, "NZM", None, time(17, 15), 0, 0, 0),
                (2, "MTJ", time(18, 45), time(18, 47), 0, 0, 134),
                (3, "KOTA", time(22, 20), time(22, 30), 0, 0, 458),
                (4, "RTM", time(1, 40), time(1, 45), 1, 1, 724),
                (5, "BRC", time(5, 15), time(5, 25), 1, 1, 985),
                (6, "ST", time(7, 5), time(7, 10), 1, 1, 1114),
                (7, "BVI", time(9, 30), time(9, 33), 1, 1, 1347),
                (8, "MMCT", time(10, 5), None, 1, 1, 1377),
            ],
            "coaches": [
                ("A1", "1A", 1, 24, 6, 4, "2-aisle-2", FIRST_AC_4_CONFIG),
                ("B1", "2A", 2, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
                ("M1", "3A", 3, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
                ("S1", "SL", 4, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
            ],
        },
        {
            "train_number": "12904",
            "train_name": "Golden Temple Mail (Demo)",
            "train_type": "SUPERFAST",
            "route_code": "12904-UP-2026",
            "days": [0, 1, 2, 3, 4, 5, 6],
            "stops": [
                (1, "NDLS", None, time(4, 0), 0, 0, 0),
                (2, "MTJ", time(5, 50), time(5, 55), 0, 0, 141),
                (3, "KOTA", time(10, 15), time(10, 25), 0, 0, 465),
                (4, "RTM", time(14, 10), time(14, 20), 0, 0, 731),
                (5, "BRC", time(18, 5), time(18, 15), 0, 0, 992),
                (6, "ST", time(19, 55), time(20, 0), 0, 0, 1121),
                (7, "MMCT", time(23, 35), None, 0, 0, 1384),
            ],
            "coaches": [
                ("B1", "2A", 1, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
                ("M1", "3A", 2, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
                ("S1", "SL", 3, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
            ],
        },
        {
            "train_number": "12060",
            "train_name": "NDLS–Kota Jan Shatabdi (Demo)",
            "train_type": "SHATABDI",
            "route_code": "12060-DN-2026",
            "days": [0, 1, 2, 3, 4, 5, 6],
            "stops": [
                (1, "NDLS", None, time(6, 50), 0, 0, 0),
                (2, "MTJ", time(8, 35), time(8, 37), 0, 0, 141),
                (3, "KOTA", time(12, 40), None, 0, 0, 465),
            ],
            "coaches": [
                ("C1", "CC", 1, 40, 10, 4, "2-aisle-2", CHAIR_CAR_4_CONFIG),
                ("D1", "2S", 2, 40, 10, 4, "2-aisle-2", CHAIR_CAR_4_CONFIG),
            ],
        },
        {
            "train_number": "12302",
            "train_name": "Howrah Rajdhani Express (Demo)",
            "train_type": "RAJDHANI",
            "route_code": "12302-DN-2026",
            "days": [0, 1, 2, 3, 4, 5, 6],
            "stops": [
                (1, "NDLS", None, time(16, 50), 0, 0, 0),
                (2, "CNB", time(21, 35), time(21, 40), 0, 0, 440),
                (3, "PRYJ", time(23, 42), time(23, 45), 0, 0, 634),
                (4, "HWH", time(9, 55), None, 1, 1, 1451),
            ],
            "coaches": [
                ("A1", "1A", 1, 24, 6, 4, "2-aisle-2", FIRST_AC_4_CONFIG),
                ("B1", "2A", 2, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
                ("M1", "3A", 3, 48, 8, 6, "2-aisle-2-side-2", BAY_6_CONFIG),
            ],
        },
    ]

    target_dates = run_dates or [
        date(2026, 11, 10),
        date(2026, 11, 11),
        date(2026, 11, 12),
        date.today(),
        date.today() + timedelta(days=1),
        date.today() + timedelta(days=2),
        date.today() + timedelta(days=3),
    ]

    seeded_runs: List[TrainRun] = []
    for t_spec in trains_spec:
        train = session.execute(
            select(Train).where(Train.train_number == t_spec["train_number"])
        ).scalar_one_or_none()
        if not train:
            train = Train(
                train_number=t_spec["train_number"],
                train_name=t_spec["train_name"],
                train_type=t_spec["train_type"],
                is_active=True,
            )
            session.add(train)
            session.flush()

        for dow in t_spec["days"]:
            exists_day = session.execute(
                select(TrainServiceDay).where(
                    TrainServiceDay.train_id == train.train_id,
                    TrainServiceDay.day_of_week == dow,
                )
            ).scalar_one_or_none()
            if not exists_day:
                session.add(TrainServiceDay(train_id=train.train_id, day_of_week=dow))

        route = session.execute(
            select(TrainRoute).where(
                TrainRoute.train_id == train.train_id,
                TrainRoute.route_code == t_spec["route_code"],
            )
        ).scalar_one_or_none()
        if not route:
            route = TrainRoute(
                train_id=train.train_id,
                route_code=t_spec["route_code"],
                effective_from=eff_date,
                effective_until=None,
                is_active=True,
            )
            session.add(route)
            session.flush()

            for seq, st_code, arr_t, dep_t, arr_off, dep_off, dist_km in t_spec["stops"]:
                session.add(
                    RouteStop(
                        route_id=route.route_id,
                        station_id=stations_by_code[st_code].station_id,
                        stop_sequence=seq,
                        arrival_time=arr_t,
                        departure_time=dep_t,
                        arrival_day_offset=arr_off,
                        departure_day_offset=dep_off,
                        distance_from_origin=dist_km,
                    )
                )
            session.flush()

        for c_code, cls_code, c_pos, cap, rows_cnt, cols_cnt, pattern, seat_cfg in t_spec["coaches"]:
            coach = session.execute(
                select(Coach).where(Coach.train_id == train.train_id, Coach.coach_code == c_code)
            ).scalar_one_or_none()
            if not coach:
                coach = Coach(
                    trip_id=None,
                    train_id=train.train_id,
                    class_id=classes_by_code[cls_code].class_id,
                    coach_position=c_pos,
                    coach_code=c_code,
                    travel_class=cls_code,
                    capacity=cap,
                    rows=rows_cnt,
                    columns_per_row=cols_cnt,
                    layout_pattern=pattern,
                )
                session.add(coach)
                session.flush()
            _build_coach_seats(session, coach, rows=rows_cnt, config=seat_cfg)

        for svc_date in target_dates:
            if svc_date.weekday() in t_spec["days"]:
                run = ensure_train_run_for_route_date(session, route, svc_date)
                seeded_runs.append(run)

    session.flush()
    return {
        "stations": len(stations_by_code),
        "classes": len(classes_by_code),
        "trains": len(trains_spec),
        "runs": len(seeded_runs),
    }
