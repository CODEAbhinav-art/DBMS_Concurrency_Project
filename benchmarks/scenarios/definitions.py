"""
Benchmark scenario definitions for SeatLock comparative concurrency experiments.

Each scenario builds a deterministic list of request specifications mapped to a
freshly seeded benchmark trip's seats so all three strategies run equivalent workloads.
"""
from dataclasses import dataclass
from typing import List, Tuple
import random
import uuid


@dataclass(frozen=True)
class ScenarioSpec:
    name: str
    description: str
    seat_pool_size: int
    total_requests: int
    concurrency: int
    hot_seat_count: int
    duplicate_factor: int = 1  # >1 for retry workload


@dataclass(frozen=True)
class RequestSpec:
    request_index: int
    seat_index: int
    idempotency_key: str
    user_email: str
    user_name: str


SCENARIOS: List[ScenarioSpec] = [
    ScenarioSpec(
        name="low_contention",
        description="Requests spread across 120 distinct seats at concurrency 20",
        seat_pool_size=120,
        total_requests=80,
        concurrency=20,
        hot_seat_count=120,
        duplicate_factor=1,
    ),
    ScenarioSpec(
        name="moderate_contention",
        description="Requests concentrated on 5 hot seats at concurrency 20",
        seat_pool_size=120,
        total_requests=80,
        concurrency=20,
        hot_seat_count=5,
        duplicate_factor=1,
    ),
    ScenarioSpec(
        name="extreme_contention",
        description="All 50 concurrent workers target 1 identical hot seat simultaneously",
        seat_pool_size=120,
        total_requests=50,
        concurrency=50,
        hot_seat_count=1,
        duplicate_factor=1,
    ),
    ScenarioSpec(
        name="retry_workload",
        description="40 requests sharing 10 Idempotency-Keys (4 retries per logical claim)",
        seat_pool_size=120,
        total_requests=40,
        concurrency=20,
        hot_seat_count=10,
        duplicate_factor=4,
    ),
]


def build_workload(spec: ScenarioSpec, seed: int = 42) -> List[RequestSpec]:
    """Generate a deterministic request sequence for a given scenario."""
    rng = random.Random(seed)

    if spec.duplicate_factor > 1:
        unique_ops = spec.total_requests // spec.duplicate_factor
        requests: List[RequestSpec] = []
        for op_idx in range(unique_ops):
            seat_idx = op_idx % spec.hot_seat_count
            shared_key = f"bench-retry-{spec.name}-op{op_idx}-{uuid.uuid4().hex[:8]}"
            email = f"retry.user.{op_idx}@seatlock.bench"
            name = f"Retry User {op_idx}"
            for dup_idx in range(spec.duplicate_factor):
                requests.append(
                    RequestSpec(
                        request_index=len(requests),
                        seat_index=seat_idx,
                        idempotency_key=shared_key,
                        user_email=email,
                        user_name=name,
                    )
                )
        rng.shuffle(requests)
        return requests

    requests = []
    for req_idx in range(spec.total_requests):
        if spec.hot_seat_count == 1:
            seat_idx = 0
        elif spec.hot_seat_count == spec.seat_pool_size:
            seat_idx = req_idx % spec.seat_pool_size
        else:
            seat_idx = rng.randrange(0, spec.hot_seat_count)

        requests.append(
            RequestSpec(
                request_index=req_idx,
                seat_index=seat_idx,
                idempotency_key=f"bench-{spec.name}-{req_idx}-{uuid.uuid4().hex[:8]}",
                user_email=f"bench.user.{req_idx}@seatlock.bench",
                user_name=f"Benchmark User {req_idx}",
            )
        )
    return requests
