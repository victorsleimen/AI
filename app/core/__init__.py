"""
Core application functionality.
"""

from app.core.config import settings
from app.core.database import DatabaseManager, with_transaction, with_retry
from app.core.exceptions import (
    BCAIException,
    DatabaseException,
    APIException,
    PipelineException,
    ConfigurationException,
    SecurityException,
    ValidationException,
    NotFoundException,
    ConflictException,
    ErrorCode,
    handle_exception
)
from app.core.security import SecurityHeaders, SecretsManager, RateLimiter, create_ssl_session
from app.core.monitoring import (
    MetricsCollector,
    HealthChecker,
    AlertManager,
    Metric,
    Alert,
    metrics_collector,
    health_checker,
    alert_manager,
    track_metric,
    setup_default_alerts,
    get_system_status
)

__all__ = [
    # Config
    "settings",
    # Database
    "DatabaseManager",
    "with_transaction",
    "with_retry",
    # Exceptions
    "BCAIException",
    "DatabaseException",
    "APIException",
    "PipelineException",
    "ConfigurationException",
    "SecurityException",
    "ValidationException",
    "NotFoundException",
    "ConflictException",
    "ErrorCode",
    "handle_exception",
    # Security
    "SecurityHeaders",
    "SecretsManager",
    "RateLimiter",
    "create_ssl_session",
    # Monitoring
    "MetricsCollector",
    "HealthChecker",
    "AlertManager",
    "Metric",
    "Alert",
    "metrics_collector",
    "health_checker",
    "alert_manager",
    "track_metric",
    "setup_default_alerts",
    "get_system_status"
]
