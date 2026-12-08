from fastapi import APIRouter
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.trips import router as trips_router
from app.api.v1.endpoints.reservations import router as reservations_router
from app.api.v1.endpoints.operations import router as operations_router
from app.api.v1.endpoints.concurrency import router as concurrency_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["Health"])
api_router.include_router(auth_router, tags=["Authentication"])
api_router.include_router(trips_router, tags=["Trips"])
api_router.include_router(reservations_router, tags=["Reservations"])
api_router.include_router(operations_router, tags=["Operations"])
api_router.include_router(concurrency_router, tags=["Concurrency Lab"])
