"""
Backend-Authoritative Route Distance & Class Fare Engine.

Calculates deterministic INR fares from PostgreSQL `fare_rules` and journey distance
derived strictly from `train_run_stops` (to_stop.distance_from_origin - from_stop.distance_from_origin).
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import uuid

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models.coach_class import CoachClass, FareRule


@dataclass(frozen=True)
class FareQuote:
    class_id: uuid.UUID
    class_code: str
    class_name: str
    distance_km: int
    base_fare: Decimal
    fare_per_km: Decimal
    distance_charge: Decimal
    reservation_charge: Decimal
    service_charge: Decimal
    per_passenger_fare: Decimal
    passenger_count: int
    total_amount: Decimal
    currency: str = "INR"


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def get_active_fare_rule(session: Session, class_id: uuid.UUID, on_date: date) -> FareRule:
    rule = (
        session.execute(
            select(FareRule)
            .where(
                FareRule.class_id == class_id,
                FareRule.effective_from <= on_date,
                or_(FareRule.effective_until.is_(None), FareRule.effective_until >= on_date),
            )
            .order_by(FareRule.effective_from.desc())
            .limit(1)
        )
        .scalar_one_or_none()
    )
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "FARE_RULE_NOT_FOUND",
                "message": f"No active fare rule found for travel class on {on_date.isoformat()}.",
            },
        )
    return rule


def calculate_route_fare(
    session: Session,
    *,
    class_id: uuid.UUID,
    distance_km: int,
    passenger_count: int,
    on_date: date,
) -> FareQuote:
    if distance_km < 0:
        raise ValueError("distance_km cannot be negative")
    if passenger_count < 1:
        raise ValueError("passenger_count must be at least 1")

    coach_class = session.get(CoachClass, class_id)
    if not coach_class:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CLASS_NOT_FOUND", "message": "Requested travel class does not exist."},
        )

    rule = get_active_fare_rule(session, class_id, on_date)
    base_fare = _q2(Decimal(rule.base_fare))
    fare_per_km = Decimal(rule.fare_per_km)
    distance_charge = _q2(Decimal(distance_km) * fare_per_km)
    reservation_charge = _q2(Decimal(rule.reservation_charge))
    service_charge = _q2(Decimal(rule.service_charge))
    per_passenger = _q2(base_fare + distance_charge + reservation_charge + service_charge)
    total_amount = _q2(per_passenger * Decimal(passenger_count))

    return FareQuote(
        class_id=coach_class.class_id,
        class_code=coach_class.class_code,
        class_name=coach_class.class_name,
        distance_km=distance_km,
        base_fare=base_fare,
        fare_per_km=fare_per_km,
        distance_charge=distance_charge,
        reservation_charge=reservation_charge,
        service_charge=service_charge,
        per_passenger_fare=per_passenger,
        passenger_count=passenger_count,
        total_amount=total_amount,
    )
