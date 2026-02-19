"""
API Request/Response schemas for BCAI application.
"""

from pydantic import BaseModel, Field
from typing import Optional, Any, Dict, List
from datetime import datetime


class PipelineRequest(BaseModel):
    """Base request model for pipeline operations."""
    batch_size: Optional[int] = Field(
        None, 
        ge=1, 
        le=100000,
        description="Number of records to process per batch"
    )
    skip_table_creation: bool = Field(
        default=False,
        description="Skip table creation if already exists"
    )


class EntitiesPipelineRequest(PipelineRequest):
    """Request model for entities pipeline."""
    pass


class KPIsPipelineRequest(PipelineRequest):
    """Request model for KPIs pipeline."""
    max_concurrent_requests: Optional[int] = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum concurrent API requests"
    )


class SiteGradesPipelineRequest(PipelineRequest):
    """Request model for site grades pipeline."""
    pass


class PipelineResponse(BaseModel):
    """Base response model for pipeline operations."""
    status: str
    message: str
    task_id: Optional[str] = None
    result: Optional[Dict[str, Any]] = None


class TaskResponse(BaseModel):
    """Response model for task status tracking."""
    task_id: str
    name: str
    status: str
    start_time: float
    end_time: Optional[float] = None
    duration: float
    result: Optional[Any] = None
    error: Optional[str] = None


class ErrorResponse(BaseModel):
    """Error response model."""
    error: Dict[str, Any]


class HealthCheckResponse(BaseModel):
    """Health check response model."""
    status: str
    checks: Optional[Dict[str, Any]] = None
    timestamp: Optional[float] = None


class AlertResponse(BaseModel):
    """Alert response model."""
    alerts: List[Dict[str, Any]]
    count: int
    timestamp: datetime

class MetricsResponse(BaseModel):
    """Metrics response model."""
    metrics: Dict[str, List[Dict[str, Any]]]
