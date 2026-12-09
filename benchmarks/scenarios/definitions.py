"""
Benchmark scenario definitions for SeatLock segment-level concurrency experiments.

Each scenario builds deterministic route-segment request sequences mapped onto
a freshly created TrainRun with 6 ordered stops (sequences 1..6) and physical RunSeats.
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
    segments: Tuple[Tuple[int, int], ...]
    duplicate_factor: int = 1


@dataclass(frozen=True)
class RequestSpec:
    request_index: int
    seat_index: int
    from_seq: int
    to_seq: int
    idempotency_key: str
    user_email: str
    user_name: str


SCENARIOS: List[ScenarioSpec] = [
    ScenarioSpec(
        name="low_contention",
        description="Requests spread across 120 seats and non-overlapping/mixed route segments at concurrency 20",
        seat_pool_size=120,
        total_requests=80,
        concurrency=20,
        hot_seat_count=120,
        segments=((1, 3), (3, 6), (2, 5)),
        duplicate_factor=1,
    ),
    ScenarioSpec(
        name="moderate_contention",
        description="Requests concentrated on 5 hot seats across overlapping [1,4), [2,5), [3,6) segments at concurrency 20",
        seat_pool_size=120,
        total_requests=80,
        concurrency=20,
        hot_seat_count=5,
        segments=((1, 4), (2, 5), (3, 6)),
        duplicate_factor=1,
    ),
    ScenarioSpec(
        name="extreme_contention",
        description="50 concurrent workers contend on 1 hot seat across overlapping & adjacent segments",
        seat_pool_size=120,
        total_requests=50,
        concurrency=50,
        hot_seat_count=1,
        segments=((1, 4), (2, 5), (4, 6)),
        duplicate_factor=1,
    ),
    ScenarioSpec(
        name="retry_workload",
        description="40 requests sharing 10 Idempotency-Keys across segment allocations (4 retries per logical claim)",
        seat_pool_size=120,
        total_requests=40,
        concurrency=20,
        hot_seat_count=10,
        segments=((1, 3), (3, 6)),
        duplicate_factor=4,
    ),
]


def build_workload(spec: ScenarioSpec, seed: int = 42) -> List[RequestSpec]:
    """Generate a deterministic segment-booking workload for a given scenario."""
    rng = random.Random(seed)

    if spec.duplicate_factor > 1:
        unique_ops = spec.total_requests // spec.duplicate_factor
        requests: List[RequestSpec] = []
        for op_idx in range(unique_ops):
            seat_idx = op_idx % spec.hot_seat_count
            from_seq, to_seq = spec.segments[op_idx % len(spec.segments)]
            shared_key = f"bench-seg-retry-{spec.name}-op{op_idx}-{uuid.uuid4().hex[:8]}"
            email = f"retry.seg.{op_idx}@seatlock.bench"
            name = f"Retry SegUser {op_idx}"
            for _dup in range(spec.duplicate_factor):
                requests.append(
                    RequestSpec(
                        request_index=len(requests),
                        seat_index=seat_idx,
                        from_seq=from_seq,
                        to_seq=to_seq,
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
        from_seq, to_seq = spec.segments[req_idx % len(spec.segments)]

        requests.append(
            RequestSpec(
                request_index=req_idx,
                seat_index=seat_idx,
                from_seq=from_seq,
                to_seq=to_seq,
                idempotency_key=f"bench-seg-{spec.name}-{req_idx}-{uuid.uuid4().hex[:8]}",
                user_email=f"bench.seg.{req_idx}@seatlock.bench",
                user_name=f"Benchmark SegUser {req_idx}",
            )
        )
    return requests
