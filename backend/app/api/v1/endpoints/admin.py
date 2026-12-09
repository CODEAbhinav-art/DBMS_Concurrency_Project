from datetime import date
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.admin import (
    AdminCoachItem,
    AdminDashboardResponse,
    AdminFareRuleItem,
    AdminRouteItem,
    AdminRouteStopItem,
    AdminRunSeatItem,
    AdminSeatItem,
    AdminStationItem,
    AdminTrainItem,
    AdminTrainRunItem,
    CreateCoachRequest,
    CreateRouteRequest,
    CreateRouteStopRequest,
    CreateSeatRequest,
    CreateStationRequest,
    CreateTrainRequest,
    GenerateScheduleRequest,
    GenerateScheduleResponse,
    SaveRouteStopsRequest,
    ToggleActiveRequest,
    UpdateCoachRequest,
    UpdateFareRuleRequest,
    UpdateRouteRequest,
    UpdateRouteStopRequest,
    UpdateRunSeatStatusRequest,
    UpdateRunSeatStatusResponse,
    UpdateSeatRequest,
    UpdateServiceDaysRequest,
    UpdateStationRequest,
    UpdateTrainRequest,
)
from app.schemas.railway import BookingDetailResponse, CancelBookingResponse
from app.services import admin_service, operations_service, railway_booking_service

router = APIRouter(prefix="/admin")


@router.get("/dashboard", response_model=AdminDashboardResponse)
def get_admin_dashboard(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.get_dashboard(db)


# --- Stations ---
@router.get("/stations", response_model=List[AdminStationItem])
def list_admin_stations(
    q: Optional[str] = Query(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_stations(db, q=q)


@router.post("/stations", response_model=AdminStationItem, status_code=status.HTTP_201_CREATED)
def create_admin_station(
    payload: CreateStationRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.create_station(db, payload)


@router.put("/stations/{station_id}", response_model=AdminStationItem)
def update_admin_station(
    station_id: uuid.UUID,
    payload: UpdateStationRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.update_station(db, station_id, payload)


@router.patch("/stations/{station_id}/status", response_model=AdminStationItem)
def toggle_admin_station_status(
    station_id: uuid.UUID,
    payload: ToggleActiveRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.toggle_station_status(db, station_id, payload.isActive)


# --- Trains ---
@router.get("/trains", response_model=List[AdminTrainItem])
def list_admin_trains(
    q: Optional[str] = Query(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_trains(db, q=q)


@router.post("/trains", response_model=AdminTrainItem, status_code=status.HTTP_201_CREATED)
def create_admin_train(
    payload: CreateTrainRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.create_train(db, payload)


@router.put("/trains/{train_id}", response_model=AdminTrainItem)
def update_admin_train(
    train_id: uuid.UUID,
    payload: UpdateTrainRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.update_train(db, train_id, payload)


@router.patch("/trains/{train_id}/status", response_model=AdminTrainItem)
def toggle_admin_train_status(
    train_id: uuid.UUID,
    payload: ToggleActiveRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.toggle_train_status(db, train_id, payload.isActive)


@router.put("/trains/{train_id}/service-days", response_model=AdminTrainItem)
def update_admin_train_days(
    train_id: uuid.UUID,
    payload: UpdateServiceDaysRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.update_service_days(db, train_id, payload.operatingDays)


# --- Routes & Stops ---
@router.get("/routes", response_model=List[AdminRouteItem])
def list_admin_routes(
    train_id: Optional[uuid.UUID] = Query(default=None, alias="trainId"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_routes(db, train_id=train_id)


@router.post("/routes", response_model=AdminRouteItem, status_code=status.HTTP_201_CREATED)
def create_admin_route(
    payload: CreateRouteRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.create_route(db, payload)


@router.put("/routes/{route_id}", response_model=AdminRouteItem)
def update_admin_route(
    route_id: uuid.UUID,
    payload: UpdateRouteRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.update_route(db, route_id, payload)


@router.get("/routes/{route_id}/stops", response_model=List[AdminRouteStopItem])
def list_admin_route_stops(
    route_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_route_stops(db, route_id)


@router.put("/routes/{route_id}/stops", response_model=AdminRouteItem)
def save_admin_route_stops(
    route_id: uuid.UUID,
    payload: SaveRouteStopsRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.save_route_stops(db, route_id, payload)


@router.post("/routes/{route_id}/stops", response_model=AdminRouteItem, status_code=status.HTTP_201_CREATED)
def add_admin_route_stop(
    route_id: uuid.UUID,
    payload: CreateRouteStopRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.add_route_stop(db, route_id, payload)


@router.put("/routes/{route_id}/stops/{stop_id}", response_model=AdminRouteItem)
def update_admin_route_stop(
    route_id: uuid.UUID,
    stop_id: uuid.UUID,
    payload: UpdateRouteStopRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.update_route_stop(db, route_id, stop_id, payload)


@router.delete("/routes/{route_id}/stops/{stop_id}", response_model=AdminRouteItem)
def delete_admin_route_stop(
    route_id: uuid.UUID,
    stop_id: uuid.UUID,
    confirm: bool = Query(default=False),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.delete_route_stop(db, route_id, stop_id, confirm_modify_with_runs=confirm)


# --- Schedules ---
@router.get("/schedules", response_model=List[AdminTrainRunItem])
def list_admin_schedules(
    train_id: Optional[uuid.UUID] = Query(default=None, alias="trainId"),
    service_date: Optional[date] = Query(default=None, alias="serviceDate"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_schedules(db, train_id=train_id, service_date=service_date)


@router.post("/schedules/generate", response_model=GenerateScheduleResponse, status_code=status.HTTP_201_CREATED)
def generate_admin_schedules(
    payload: GenerateScheduleRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.generate_schedules(db, payload)


@router.post("/schedules/{train_run_id}/cancel", response_model=AdminTrainRunItem)
def cancel_admin_schedule(
    train_run_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.cancel_train_run(db, train_run_id)


@router.get("/schedules/{train_run_id}/run-seats", response_model=List[AdminRunSeatItem])
def list_admin_run_seats(
    train_run_id: uuid.UUID,
    coach_id: Optional[uuid.UUID] = Query(default=None, alias="coachId"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_run_seats(db, train_run_id, coach_id=coach_id)


@router.patch("/run-seats/{run_seat_id}/status", response_model=UpdateRunSeatStatusResponse)
def toggle_admin_run_seat_status(
    run_seat_id: uuid.UUID,
    payload: UpdateRunSeatStatusRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    res = operations_service.update_run_seat_maintenance(db, str(run_seat_id), payload.isEnabled)
    return UpdateRunSeatStatusResponse(
        runSeatId=uuid.UUID(res.runSeatId),
        seatNumber=res.seatNumber,
        isEnabled=res.isEnabled,
        message=res.message,
    )


# --- Coaches & Seats ---
@router.get("/coaches", response_model=List[AdminCoachItem])
def list_admin_coaches(
    train_id: Optional[uuid.UUID] = Query(default=None, alias="trainId"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_coaches(db, train_id=train_id)


@router.post("/coaches", response_model=AdminCoachItem, status_code=status.HTTP_201_CREATED)
def create_admin_coach(
    payload: CreateCoachRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.create_coach(db, payload)


@router.put("/coaches/{coach_id}", response_model=AdminCoachItem)
def update_admin_coach(
    coach_id: uuid.UUID,
    payload: UpdateCoachRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.update_coach(db, coach_id, payload)


@router.get("/coaches/{coach_id}/seats", response_model=List[AdminSeatItem])
def list_admin_coach_seats(
    coach_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_coach_seats(db, coach_id)


@router.post("/coaches/{coach_id}/seats", response_model=AdminSeatItem, status_code=status.HTTP_201_CREATED)
def add_admin_coach_seat(
    coach_id: uuid.UUID,
    payload: CreateSeatRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.add_seat(db, coach_id, payload)


@router.put("/coaches/{coach_id}/seats/{seat_id}", response_model=AdminSeatItem)
def update_admin_coach_seat(
    coach_id: uuid.UUID,
    seat_id: uuid.UUID,
    payload: UpdateSeatRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.update_seat(db, coach_id, seat_id, payload)


# --- Fare Rules ---
@router.get("/fares", response_model=List[AdminFareRuleItem])
def list_admin_fares(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_fares(db)


@router.put("/fares/{fare_rule_id}", response_model=AdminFareRuleItem)
def update_admin_fare(
    fare_rule_id: uuid.UUID,
    payload: UpdateFareRuleRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.update_fare(db, fare_rule_id, payload)


# --- Bookings ---
@router.get("/bookings", response_model=List[BookingDetailResponse])
def list_admin_bookings(
    pnr: Optional[str] = Query(default=None),
    train_number: Optional[str] = Query(default=None, alias="trainNumber"),
    service_date: Optional[date] = Query(default=None, alias="date"),
    booking_status: Optional[str] = Query(default=None, alias="status"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_service.list_admin_bookings(
        db,
        pnr=pnr,
        train_number=train_number,
        service_date=service_date,
        booking_status=booking_status,
    )


@router.get("/bookings/{pnr}", response_model=BookingDetailResponse)
def get_admin_booking(
    pnr: str,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return railway_booking_service.get_booking_by_pnr(db, pnr=pnr, current_user=admin_user)


@router.post("/bookings/{pnr}/cancel", response_model=CancelBookingResponse)
def cancel_admin_booking(
    pnr: str,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return railway_booking_service.cancel_booking(db, pnr=pnr, current_user=admin_user)
