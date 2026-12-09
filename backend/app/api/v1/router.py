from fastapi import APIRouter
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.trips import router as trips_router
from app.api.v1.endpoints.reservations import router as reservations_router
from app.api.v1.endpoints.railway import router as railway_router
from app.api.v1.endpoints.bookings import router as bookings_router
from app.api.v1.endpoints.admin import router as admin_router
from app.api.v1.endpoints.operations import router as operations_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["Health"])
api_router.include_router(auth_router, tags=["Authentication"])
api_router.include_router(railway_router, tags=["Railway Search & Availability"])
api_router.include_router(bookings_router, tags=["PNR Bookings"])
api_router.include_router(admin_router, tags=["Admin Management"])
api_router.include_router(trips_router, tags=["Trips (Legacy)"])
api_router.include_router(reservations_router, tags=["Reservations (Legacy)"])
api_router.include_router(operations_router, tags=["Operations (Internal)"])
