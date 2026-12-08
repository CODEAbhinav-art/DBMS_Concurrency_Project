from decimal import Decimal
from dataclasses import dataclass

# Exact constants matching frontend/src/lib/pricing.ts
FIXED_RESERVATION_FEE = Decimal("50.00")
FIXED_SERVICE_FEE = Decimal("100.00")


@dataclass(frozen=True)
class PricingBreakdown:
    base_fare: Decimal
    berth_modifier: Decimal
    reservation_fee: Decimal
    service_fee: Decimal
    total_amount: Decimal


def calculate_pricing(base_fare: Decimal, berth_modifier: Decimal = Decimal("0.00")) -> PricingBreakdown:
    """
    Unified, single-source-of-truth pricing engine for SeatLock.
    Formula: Total = Base Fare + Berth Modifier + Reservation Fee (₹50) + Service Charge (₹100)
    All calculations strictly use Python Decimal for financial exactness.
    """
    total = base_fare + berth_modifier + FIXED_RESERVATION_FEE + FIXED_SERVICE_FEE
    return PricingBreakdown(
        base_fare=base_fare,
        berth_modifier=berth_modifier,
        reservation_fee=FIXED_RESERVATION_FEE,
        service_fee=FIXED_SERVICE_FEE,
        total_amount=total,
    )
