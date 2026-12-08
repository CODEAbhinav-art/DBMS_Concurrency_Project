from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.concurrency import (
    ConcurrencySimulationRequest,
    ConcurrencySimulationResponse,
)
from app.services.concurrency_service import run_concurrency_simulation

router = APIRouter()


@router.post("/concurrency/simulate", response_model=ConcurrencySimulationResponse)
def post_run_concurrency_simulation(
    payload: ConcurrencySimulationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConcurrencySimulationResponse:
    """
    Execute a live multi-threaded PostgreSQL contention experiment
    (hot-seat race, idempotency retry storm, or 3-strategy comparison)
    and return measured latency percentiles, outcomes, and invariant checks.
    """
    return run_concurrency_simulation(db, payload)
