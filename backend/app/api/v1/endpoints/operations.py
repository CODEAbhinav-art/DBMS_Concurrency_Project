from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_operator
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.operations import (
    OperationsOverviewResponse,
    RunSeatMaintenanceRequest,
    RunSeatMaintenanceResponse,
    SeatMaintenanceUpdateRequest,
    SeatMaintenanceUpdateResponse,
    WorkerRunResponse,
)
from app.services import operations_service
from app.workers.expiry_worker import expire_batch
from app.workers.outbox_worker import process_outbox_batch

router = APIRouter()


def _session_factory_for_request(db: Session):
    """Ensure manual worker runs target the same DB engine as the request session."""
    bind = db.get_bind()
    engine = getattr(bind, "engine", bind)
    from sqlalchemy.orm import sessionmaker
    return sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)


@router.get("/operations/overview", response_model=OperationsOverviewResponse)
def get_overview(
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> OperationsOverviewResponse:
    """Fetch live PostgreSQL inventory, reservation, payment, outbox, and invariant state."""
    return operations_service.get_operations_overview(db)


@router.post("/operations/workers/expire", response_model=WorkerRunResponse)
def run_expiry_worker_once(
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> WorkerRunResponse:
    """Trigger one bounded batch of the hold expiry worker safely."""
    factory = _session_factory_for_request(db)
    expired = expire_batch(session_factory=factory, limit=50)
    return WorkerRunResponse(
        action="expiry_worker",
        processed=expired,
        details={"expiredHolds": expired},
    )


@router.post("/operations/workers/outbox", response_model=WorkerRunResponse)
def run_outbox_worker_once(
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> WorkerRunResponse:
    """Trigger one bounded batch of the transactional outbox worker safely."""
    factory = _session_factory_for_request(db)
    stats = process_outbox_batch(session_factory=factory, limit=50)
    return WorkerRunResponse(
        action="outbox_worker",
        processed=stats["published"],
        details=stats,
    )


@router.patch("/operations/seats/{trip_id}/{seat_id}/status", response_model=SeatMaintenanceUpdateResponse)
def toggle_seat_maintenance(
    trip_id: str,
    seat_id: str,
    payload: SeatMaintenanceUpdateRequest,
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> SeatMaintenanceUpdateResponse:
    """Toggle an AVAILABLE seat to DISABLED for maintenance or restore DISABLED -> AVAILABLE."""
    return operations_service.update_seat_maintenance_status(
        session=db,
        trip_id=trip_id,
        seat_id=seat_id,
        target_status=payload.status,
    )


@router.patch("/operations/run-seats/{run_seat_id}/status", response_model=RunSeatMaintenanceResponse)
def toggle_run_seat_maintenance(
    run_seat_id: str,
    payload: RunSeatMaintenanceRequest,
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> RunSeatMaintenanceResponse:
    """Enable or disable a route-run seat when no active segment allocations occupy it."""
    return operations_service.update_run_seat_maintenance(
        session=db,
        run_seat_id=run_seat_id,
        is_enabled=payload.isEnabled,
    )
