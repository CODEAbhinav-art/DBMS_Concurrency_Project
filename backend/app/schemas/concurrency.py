from typing import List, Literal, Optional
from pydantic import BaseModel, Field


ConcurrencyStrategy = Literal["select_for_update", "conditional_update", "serializable"]
SimulationMode = Literal["hot_seat", "idempotency_storm", "compare_strategies"]


class ConcurrencySimulationRequest(BaseModel):
    mode: SimulationMode = "hot_seat"
    strategy: ConcurrencyStrategy = "select_for_update"
    concurrency: int = Field(default=50, ge=2, le=60)
    seatCount: int = Field(default=1, ge=1, le=20)


class ThreadOutcomeItem(BaseModel):
    workerIndex: int
    outcome: Literal["SUCCESS", "CONFLICT", "ERROR"]
    retries: int
    latencyMs: float
    reservationRef: Optional[str] = None
    detail: Optional[str] = None


class StrategyRunResult(BaseModel):
    strategy: ConcurrencyStrategy
    strategyLabel: str
    concurrency: int
    totalRequests: int
    successCount: int
    uniqueReservationsCreated: int
    conflictCount: int
    errorCount: int
    totalRetries: int
    wallTimeMs: float
    throughputRps: float
    minMs: float
    p50Ms: float
    p95Ms: float
    p99Ms: float
    maxMs: float
    duplicateActiveReservations: int
    inventoryInconsistencies: int
    winnerRef: Optional[str] = None
    threadSample: List[ThreadOutcomeItem] = Field(default_factory=list)


class ConcurrencySimulationResponse(BaseModel):
    mode: SimulationMode
    concurrency: int
    databaseEngine: str
    isolationNote: str
    invariantPassed: bool
    results: List[StrategyRunResult]
