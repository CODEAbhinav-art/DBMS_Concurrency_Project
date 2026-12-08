from dataclasses import dataclass
from decimal import Decimal
import secrets
from typing import Literal, Optional


@dataclass(frozen=True)
class PaymentSimulationResult:
    """Result returned by the deterministic local payment simulator."""
    succeeded: bool
    status: Literal["SUCCEEDED", "FAILED"]
    provider_reference: str
    failure_reason: Optional[str] = None


def simulate_payment(
    reservation_reference: str,
    amount: Decimal,
    currency: str = "INR",
    payment_method: str = "SIMULATED_CARD",
    outcome: Literal["SUCCESS", "FAILURE"] = "SUCCESS",
    transaction_reference: Optional[str] = None,
) -> PaymentSimulationResult:
    """
    Local payment simulator without any external payment gateway.
    Produces a unique provider reference and explicit success or failure result.
    """
    provider_ref = transaction_reference or f"SIM-PAY-{secrets.token_hex(5).upper()}"

    if outcome == "FAILURE":
        return PaymentSimulationResult(
            succeeded=False,
            status="FAILED",
            provider_reference=provider_ref,
            failure_reason=(
                f"Simulated {payment_method} authorization declined for "
                f"{reservation_reference} ({currency} {amount})."
            ),
        )

    return PaymentSimulationResult(
        succeeded=True,
        status="SUCCEEDED",
        provider_reference=provider_ref,
        failure_reason=None,
    )
