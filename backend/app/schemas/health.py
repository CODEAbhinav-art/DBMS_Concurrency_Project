from datetime import datetime
from typing import Dict, Any
from pydantic import BaseModel, Field


class DatabaseHealth(BaseModel):
    connected: bool = Field(..., description="Whether database connection and query succeeded")
    dialect: str = Field(..., description="Database dialect and driver")
    latency_ms: float = Field(..., description="Query execution latency in milliseconds")
    server_time: str = Field(..., description="Current PostgreSQL server timestamp")


class HealthResponse(BaseModel):
    status: str = Field("healthy", description="Application health status (healthy | degraded | unhealthy)")
    environment: str = Field(..., description="Current deployment environment")
    project: str = Field(..., description="Project name")
    database: DatabaseHealth = Field(..., description="PostgreSQL connectivity health details")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Timestamp of health check")
