from contextlib import asynccontextmanager
import logging
import sys
import threading
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.logging import setup_logging
from app.api.v1.router import api_router
from app.workers.expiry_worker import expire_batch
from app.workers.outbox_worker import process_outbox_batch

# Initialize structured logging
setup_logging()
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = threading.Event()
    worker_thread = None

    if settings.ENABLE_BACKGROUND_WORKERS and "pytest" not in sys.modules:
        def _worker_loop() -> None:
            log.info("Background expiry & outbox worker thread started")
            while not stop_event.wait(5.0):
                try:
                    expired = expire_batch(limit=50)
                    if expired:
                        log.info("Background expiry worker expired %s hold(s)", expired)
                except Exception:
                    log.exception("Background expiry worker iteration failed")
                try:
                    stats = process_outbox_batch(limit=50)
                    if stats["processed"]:
                        log.info("Background outbox worker processed batch: %s", stats)
                except Exception:
                    log.exception("Background outbox worker iteration failed")

        worker_thread = threading.Thread(
            target=_worker_loop,
            name="seatlock-background-workers",
            daemon=True,
        )
        worker_thread.start()

    try:
        yield
    finally:
        if worker_thread is not None:
            stop_event.set()
            worker_thread.join(timeout=2.0)


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="SeatLock — Concurrency-Safe Railway Reservation & Seat Allocation Engine",
    docs_url=f"{settings.API_V1_PREFIX}/docs",
    redoc_url=f"{settings.API_V1_PREFIX}/redoc",
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API v1 routes
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/", include_in_schema=False)
def root():
    return {
        "project": settings.PROJECT_NAME,
        "docs": f"{settings.API_V1_PREFIX}/docs",
        "health": f"{settings.API_V1_PREFIX}/health",
    }
