from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.trips import TripResponse, CoachResponse, SeatResponse
from app.services import trips_service

router = APIRouter()


@router.get("/trips", response_model=List[TripResponse])
def get_trips(
    origin: Optional[str] = Query(None, description="Departure station code or group (NDLS, NZM, ALL_DEL)"),
    destination: Optional[str] = Query(None, description="Arrival station code or group (MMCT, CSMT, ALL_BOM)"),
    date: Optional[str] = Query(None, description="Travel date (YYYY-MM-DD)"),
    travelClass: Optional[str] = Query(None, description="Travel class (1A, 2A, 3A, SL)"),
    db: Session = Depends(get_db),
) -> List[TripResponse]:
    """
    Search available railway trips matching exact station code or city grouping criteria.
    """
    return trips_service.list_trips(
        session=db,
        origin=origin,
        destination=destination,
        travel_date=date,
        travel_class=travelClass,
    )


@router.get("/trips/{trip_id}", response_model=TripResponse)
def get_trip(
    trip_id: str,
    db: Session = Depends(get_db),
) -> TripResponse:
    """
    Fetch single trip by UUID.
    """
    trip = trips_service.get_trip_by_id(db, trip_id)
    if not trip:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TRIP_NOT_FOUND", "message": f"Trip '{trip_id}' does not exist."},
        )
    return trip


@router.get("/trips/{trip_id}/coaches", response_model=List[CoachResponse])
def get_coaches(
    trip_id: str,
    db: Session = Depends(get_db),
) -> List[CoachResponse]:
    """
    Fetch coach manifest and live available seat counts for a trip.
    """
    coaches = trips_service.list_coaches_by_trip(db, trip_id)
    if not coaches:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TRIP_NOT_FOUND", "message": f"No coaches found for trip '{trip_id}'."},
        )
    return coaches


@router.get("/trips/{trip_id}/seats", response_model=List[SeatResponse])
def get_seats(
    trip_id: str,
    coachId: str = Query(..., description="Target carriage coach UUID"),
    db: Session = Depends(get_db),
) -> List[SeatResponse]:
    """
    Fetch live seat inventory status (AVAILABLE, HELD, BOOKED, DISABLED) from PostgreSQL.
    """
    seats = trips_service.list_seats_by_coach(db, trip_id, coachId)
    if not seats:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SEATS_NOT_FOUND", "message": f"No seats found for trip '{trip_id}' and coach '{coachId}'."},
        )
    return seats
