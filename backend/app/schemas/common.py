from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class ErrorDetails(BaseModel):
    tripId: Optional[str] = None
    seatId: Optional[str] = None
    conflictType: Optional[str] = None
    retryable: bool = False
    extra: Optional[Dict[str, Any]] = None


class ErrorResponse(BaseModel):
    code: str = Field(..., description="Standardized error code")
    message: str = Field(..., description="Human-readable error description")
    details: Optional[Dict[str, Any]] = Field(default=None, description="Diagnostic conflict details")
