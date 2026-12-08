import time
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.config import settings
from app.schemas.health import HealthResponse, DatabaseHealth

router = APIRouter()


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def get_health(db: Session = Depends(get_db)) -> HealthResponse:
    """
    Verify application health, PostgreSQL connection, and live query execution.
    """
    start_time = time.perf_counter()
    try:
        result = db.execute(text("SELECT 1, NOW()")).fetchone()
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

        if not result or result[0] != 1:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connectivity verification query returned unexpected result",
            )

        db_server_time = result[1].isoformat() if result[1] else datetime.now(timezone.utc).isoformat()

        return HealthResponse(
            status="healthy",
            environment=settings.ENVIRONMENT,
            project=settings.PROJECT_NAME,
            database=DatabaseHealth(
                connected=True,
                dialect="postgresql+psycopg",
                latency_ms=latency_ms,
                server_time=db_server_time,
            ),
            timestamp=datetime.now(timezone.utc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection error: {str(exc)}",
        )
