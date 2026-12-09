from typing import List, Optional
from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.railway import (
    BookingDetailResponse,
    CancelBookingResponse,
    ConfirmBookingRequest,
    CreateBookingRequest,
)
from app.services import railway_booking_service

router = APIRouter()


@router.post(
    "/bookings",
    response_model=BookingDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create PNR Booking & Hold Segment Seat Allocations",
)
def create_booking(
    payload: CreateBookingRequest,
    response: Response,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result, is_replay = railway_booking_service.create_booking(
        db,
        payload=payload,
        current_user=current_user,
        idempotency_key=idempotency_key,
    )
    if is_replay:
        response.status_code = status.HTTP_200_OK
    return result


@router.get(
    "/bookings",
    response_model=List[BookingDetailResponse],
    summary="List PNR Bookings for Authenticated User",
)
def list_bookings(
    booking_status: Optional[str] = Query(default=None, alias="status"),
    scope: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return railway_booking_service.list_bookings_for_user(
        db,
        current_user=current_user,
        status_filter=booking_status,
        scope_all=(scope == "all"),
    )


@router.get(
    "/bookings/{pnr}",
    response_model=BookingDetailResponse,
    summary="Retrieve PNR Booking Details",
)
def get_booking(
    pnr: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return railway_booking_service.get_booking_by_pnr(db, pnr=pnr, current_user=current_user)


@router.post(
    "/bookings/{pnr}/confirm",
    response_model=BookingDetailResponse,
    summary="Simulate Payment & Confirm Held PNR Booking",
)
def confirm_booking(
    pnr: str,
    payload: ConfirmBookingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return railway_booking_service.confirm_booking(
        db,
        pnr=pnr,
        current_user=current_user,
        payment_method=payload.paymentMethod,
        simulated_outcome=payload.simulatedOutcome,
    )


@router.post(
    "/bookings/{pnr}/cancel",
    response_model=CancelBookingResponse,
    summary="Cancel Booking & Release Segment Allocations",
)
def cancel_booking_post(
    pnr: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return railway_booking_service.cancel_booking(db, pnr=pnr, current_user=current_user)


@router.delete(
    "/bookings/{pnr}",
    response_model=CancelBookingResponse,
    summary="Release/Cancel PNR Booking",
)
def cancel_booking_delete(
    pnr: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return railway_booking_service.cancel_booking(db, pnr=pnr, current_user=current_user)
