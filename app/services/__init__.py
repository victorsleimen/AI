"""
Business services for BCAI application.
"""

# Note: To avoid RuntimeWarning when running modules as scripts,
# we don't import submodules here. Import directly from the submodule:
# from app.services.refresh_db import refresh_database
# from app.services.scheduler import schedule_pipeline
from app.services.operational_analytics import OperationalAnalyticsService

# Base service class and configurations
from app.services.base import (
    BaseService,
    ServiceRegistry,
    MLConfig,
    AnalyticsConfig,
    DatabaseConfig,
)

__all__ = [
    "refresh_database",
    "schedule_pipeline",
    "OperationalAnalyticsService",
    # New exports
    "BaseService",
    "ServiceRegistry",
    "MLConfig",
    "AnalyticsConfig",
    "DatabaseConfig",
]
