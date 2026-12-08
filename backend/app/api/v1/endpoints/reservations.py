from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models.reservation import Reservation
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.reservations import (
    ReservationHoldRequest,
    ReservationHoldResponse,
    ReservationResponse,
    ReservationConfirmRequest,
)
from app.services import reservation_service

router = APIRouter()


@router.get("/reservations", response_model=list[ReservationResponse])
def list_my_reservations(
    include_all: bool = Query(False, alias="all", description="Operator-only flag to view all passengers"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return reservations belonging to the authenticated user (or all for OPERATOR when all=true)."""
    stmt = select(Reservation.reservation_reference)
    if not (include_all and current_user.role == "OPERATOR"):
        stmt = stmt.where(Reservation.user_id == current_user.id)
    refs = db.execute(stmt.order_by(Reservation.created_at.desc())).scalars().all()
    return [reservation_service.get_reservation_by_ref(db, ref, actor_user=current_user) for ref in refs]


@router.post("/reservations", response_model=ReservationHoldResponse, status_code=status.HTTP_201_CREATED)
def post_reservation_hold(
    data: ReservationHoldRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Acquire a temporary 10-minute hold on a physical seat for the authenticated user.
    Enforces row-level lock on inventory and partial unique index on active reservations.
    """
    return reservation_service.create_reservation_hold(
        session=db,
        data=data,
        idempotency_key=idempotency_key,
        authenticated_user=current_user,
    )


@router.get("/reservations/{reservation_id}", response_model=ReservationResponse)
def get_reservation(
    reservation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationResponse:
    """
    Fetch reservation lifecycle details and itemized pricing breakdown.
    Requires ownership or OPERATOR role.
    """
    res = reservation_service.get_reservation_by_ref(db, reservation_id, actor_user=current_user)
    if not res:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RESERVATION_NOT_FOUND", "message": f"Reservation '{reservation_id}' was not found."},
        )
    return res


@router.post("/reservations/{reservation_id}/confirm", response_model=ReservationResponse)
def post_confirm_reservation(
    reservation_id: str,
    payload: Optional[ReservationConfirmRequest] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationResponse:
    """
    Commit a HELD reservation to CONFIRMED after running the local payment simulator.
    Requires ownership or OPERATOR role.
    """
    req = payload or ReservationConfirmRequest()
    return reservation_service.confirm_reservation(
        session=db,
        identifier=reservation_id,
        payment_method=req.paymentMethod or "SIMULATED_CARD",
        payment_outcome=req.paymentOutcome,
        transaction_reference=req.transactionReference,
        actor_user=current_user,
    )


@router.delete("/reservations/{reservation_id}")
def delete_reservation_hold(
    reservation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Explicitly cancel an active seat hold and return the berth back to AVAILABLE inventory.
    Requires ownership or OPERATOR role.
    """
    return reservation_service.cancel_reservation(
        session=db,
        identifier=reservation_id,
        actor_user=current_user,
    )


@router.post("/reservations/{reservation_id}/cancel")
def post_cancel_reservation_hold(
    reservation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """POST alias for cancelling an active seat hold and releasing inventory."""
    return reservation_service.cancel_reservation(
        session=db,
        identifier=reservation_id,
        actor_user=current_user,
    )
