from datetime import date
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.railway import (
    CoachClassResponse,
    RunAvailabilityResponse,
    StationResponse,
    TrainRunRouteResponse,
    TrainSearchResultItem,
)
from app.services import railway_search_service

router = APIRouter()


@router.get(
    "/stations",
    response_model=List[StationResponse],
    summary="List Active Railway Stations",
)
def get_stations(db: Session = Depends(get_db)):
    return railway_search_service.list_stations(db)


@router.get(
    "/classes",
    response_model=List[CoachClassResponse],
    summary="List Railway Travel Classes",
)
def get_classes(db: Session = Depends(get_db)):
    return railway_search_service.list_coach_classes(db)


@router.get(
    "/trains/search",
    response_model=List[TrainSearchResultItem],
    summary="Search Trains Dynamically Between Any Two Route Stations",
)
def search_trains(
    from_station: str = Query(..., alias="from", min_length=2, max_length=10),
    to_station: str = Query(..., alias="to", min_length=2, max_length=10),
    journey_date: date = Query(..., alias="date"),
    travel_class: Optional[str] = Query(default=None, alias="travelClass"),
    db: Session = Depends(get_db),
):
    return railway_search_service.search_trains(
        db,
        from_code=from_station,
        to_code=to_station,
        journey_date=journey_date,
        travel_class=travel_class,
    )


@router.get(
    "/train-runs/{train_run_id}/route",
    response_model=TrainRunRouteResponse,
    summary="Inspect Dated Train Run Route & Intermediate Stops",
)
def get_train_run_route(
    train_run_id: uuid.UUID,
    from_station: Optional[str] = Query(default=None, alias="from"),
    to_station: Optional[str] = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
):
    return railway_search_service.get_train_run_route(
        db,
        train_run_id=train_run_id,
        from_code=from_station,
        to_code=to_station,
    )


@router.get(
    "/train-runs/{train_run_id}/availability",
    response_model=RunAvailabilityResponse,
    summary="Get Segment-Specific Coach, Seat & Fare Availability",
)
def get_run_availability(
    train_run_id: uuid.UUID,
    from_station: str = Query(..., alias="from", min_length=2, max_length=10),
    to_station: str = Query(..., alias="to", min_length=2, max_length=10),
    travel_class: str = Query(default="2A", alias="travelClass", min_length=1, max_length=10),
    passengers: int = Query(default=1, ge=1, le=6),
    include_seats: bool = Query(default=True, alias="includeSeats"),
    db: Session = Depends(get_db),
):
    return railway_search_service.get_run_availability(
        db,
        train_run_id=train_run_id,
        from_code=from_station,
        to_code=to_station,
        class_code=travel_class,
        passenger_count=passengers,
        include_seats=include_seats,
    )
