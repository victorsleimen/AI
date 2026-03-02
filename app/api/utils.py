"""
API Utilities for BCAI Application

Provides common utilities for API endpoints including:
- Pagination helpers
- Request/response models
- Common decorators
"""

from typing import TypeVar, Generic, List, Optional, Any, Dict
from dataclasses import dataclass, field
from pydantic import BaseModel, Field
from math import ceil


T = TypeVar('T')


@dataclass
class PaginationParams:
    """Standard pagination parameters."""
    page: int = Field(default=1, ge=1, description="Page number (1-indexed)")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")
    
    @property
    def offset(self) -> int:
        """Calculate offset for database query."""
        return (self.page - 1) * self.page_size
    
    @property
    def limit(self) -> int:
        """Limit for database query."""
        return self.page_size


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated response model."""
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_previous: bool
    
    @classmethod
    def create(
        cls,
        items: List[T],
        total: int,
        page: int = 1,
        page_size: int = 20
    ) -> 'PaginatedResponse[T]':
        """Create a paginated response."""
        total_pages = ceil(total / page_size) if page_size > 0 else 0
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_previous=page > 1
        )


@dataclass
class APIResponse:
    """Standard API response wrapper."""
    status: str = "success"
    message: Optional[str] = None
    data: Optional[Any] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ErrorResponse:
    """Standard error response."""
    status: str = "error"
    error_code: str
    message: str
    details: Optional[Dict[str, Any]] = None


def paginate_list(
    items: List[Any],
    page: int = 1,
    page_size: int = 20
) -> Dict[str, Any]:
    """
    Paginate a list of items.
    
    Args:
        items: Full list of items
        page: Page number (1-indexed)
        page_size: Items per page
    
    Returns:
        Dictionary with paginated data and metadata
    """
    total = len(items)
    total_pages = ceil(total / page_size) if page_size > 0 else 0
    
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    
    return {
        "items": items[start_idx:end_idx],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_previous": page > 1
    }


# ============== Rate Limiting Configuration ==============

class RateLimitConfig:
    """Rate limiting configuration for different endpoint types."""
    
    # Requests per minute
    RATE_LIMIT_DEFAULT = 60
    RATE_LIMIT_HEALTHY = 200
    RATE_LIMIT_ANALYTICS = 30  # Expensive ML operations
    RATE_LIMIT_RECOMMENDATIONS = 50
    RATE_LIMIT_PIPELINE = 10
    
    # Burst allowances
    BURST_DEFAULT = 10
    BURST_ANALYTICS = 5
    
    @classmethod
    def get_limit(cls, endpoint_type: str) -> tuple:
        """Get rate limit tuple (requests, burst) for endpoint type."""
        limits = {
            "default": (cls.RATE_LIMIT_DEFAULT, cls.BURST_DEFAULT),
            "analytics": (cls.RATE_LIMIT_ANALYTICS, cls.BURST_ANALYTICS),
            "recommendations": (cls.RATE_LIMIT_RECOMMENDATIONS, cls.BURST_DEFAULT),
            "pipeline": (cls.RATE_LIMIT_PIPELINE, cls.BURST_DEFAULT),
            "health": (cls.RATE_LIMIT_HEALTHY, cls.BURST_DEFAULT * 2),
        }
        return limits.get(endpoint_type, limits["default"])
