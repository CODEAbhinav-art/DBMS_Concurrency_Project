from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.trips import router as trips_router
from app.api.v1.endpoints.reservations import router as reservations_router

__all__ = ["health_router", "trips_router", "reservations_router"]
