"""
Base Service Class for BCAI Services

Provides a shared base class for all service classes to reduce code duplication.
Handles database connections, common utilities, and shared configuration.
"""

from typing import Optional, Dict, Any, List
from functools import lru_cache

from loguru import logger

from app.core.config import settings
from app.core.database import DatabaseManager


class BaseService:
    """
    Base class for all service classes.
    
    Provides:
    - Shared database manager initialization
    - Common configuration access
    - Utility methods
    """
    
    # Default pool settings (can be overridden in subclasses)
    DEFAULT_POOL_SIZE = 10  # Increased from 5 for better concurrency
    DEFAULT_MAX_OVERFLOW = 20  # Increased from 10
    
    def __init__(self, service_name: str, pool_size: Optional[int] = None):
        """
        Initialize base service.
        
        Args:
            service_name: Unique name for this service (used for singleton key)
            pool_size: Optional custom pool size (defaults to class setting)
        """
        self.service_name = service_name
        self._db_manager: Optional[DatabaseManager] = None
        self._pool_size = pool_size or self.DEFAULT_POOL_SIZE
        self._max_overflow = self.DEFAULT_MAX_OVERFLOW
        
    @property
    def db_manager(self) -> DatabaseManager:
        """Get or create database manager for this service."""
        if self._db_manager is None:
            # Use singleton pattern with service-specific name
            self._db_manager = DatabaseManager.get_instance(
                f"{self.service_name}_db",
                database_url=settings.target_database_url,
                pool_size=self._pool_size,
                max_overflow=self._max_overflow,
                pool_timeout=settings.db_pool_timeout,
                pool_recycle=settings.db_pool_recycle,
                pool_pre_ping=settings.db_pool_pre_ping
            )
            logger.debug(f"Database manager initialized for {self.service_name}")
        return self._db_manager
    
    def test_connection(self) -> bool:
        """Test database connection."""
        try:
            return self.db_manager.test_connection()
        except Exception as e:
            logger.error(f"Connection test failed for {self.service_name}: {e}")
            return False


class ServiceRegistry:
    """
    Registry for managing service instances.
    
    Provides centralized service management and lifecycle control.
    """
    
    _services: Dict[str, BaseService] = {}
    
    @classmethod
    def register(cls, name: str, service: BaseService) -> None:
        """Register a service instance."""
        cls._services[name] = service
        logger.info(f"Service registered: {name}")
    
    @classmethod
    def get(cls, name: str) -> Optional[BaseService]:
        """Get a registered service by name."""
        return cls._services.get(name)
    
    @classmethod
    def get_all(cls) -> Dict[str, BaseService]:
        """Get all registered services."""
        return cls._services.copy()
    
    @classmethod
    def health_check_all(cls) -> Dict[str, Dict[str, Any]]:
        """
        Run health check on all registered services.
        
        Returns:
            Dictionary with health status for each service
        """
        results = {}
        for name, service in cls._services.items():
            results[name] = {
                "healthy": service.test_connection(),
                "service_name": service.service_name
            }
        return results
    
    @classmethod
    def clear(cls) -> None:
        """Clear all registered services (mainly for testing)."""
        cls._services.clear()
        DatabaseManager.close_all()
        logger.info("Service registry cleared")


# ============== Configuration Constants ==============

# ML Model Configuration
class MLConfig:
    """Configuration constants for ML models."""
    
    # Anomaly Detection
    ANOMALY_CONTAMINATION = 0.1
    ANOMALY_RANDOM_STATE = 42
    ANOMALY_N_ESTIMATORS = 100
    
    # Recommendation Engine
    RECOMMENDATION_GRADE_THRESHOLD = 7.0
    RECOMMENDATION_CRITICAL_GRADE = 6.0
    RECOMMENDATION_PROBABILITY_THRESHOLD = 0.5
    
    # Confidence calculations
    INTERFERENCE_CONFIDENCE_BASE = 0.4
    INTERFERENCE_CONFIDENCE_PER_INDICATOR = 0.15
    INTERFERENCE_CONFIDENCE_MAX = 0.95
    
    # Equipment detection
    EQUIPMENT_CONFIDENCE_PER_ISSUE = 0.3
    EQUIPMENT_VARIANCE_WEIGHT = 0.2
    
    # Antenna misalignment
    MISALIGNMENT_DEGRADATION_THRESHOLD = 0.15
    MISALIGNMENT_INSTABILITY_THRESHOLD = 0.10
    MISALIGNMENT_CORRELATION_THRESHOLD = 0.7
    MISALIGNMENT_MIN_SCORE = 0.5
    
    # Satellite detection
    SATELLITE_DEGRADATION_THRESHOLD = 0.15
    SATELLITE_SIMULTANEOUS_THRESHOLD = 2
    SATELLITE_UNDERPERFORMANCE_GRADE = 7.0
    SATELLITE_CONGESTION_THRESHOLD = 0.7


# Analytics Configuration
class AnalyticsConfig:
    """Configuration constants for analytics services."""
    
    # Traffic analysis
    TRAFFIC_TREND_WINDOW_HOURS = 168  # 1 week
    TRAFFIC_TREND_SIGNIFICANT_CHANGE = 30.0  # percent
    TRAFFIC_HOURS_FOR_COMPARISON = 24
    
    # Capacity prediction
    CAPACITY_PREDICTION_CONGESTION_THRESHOLD = 0.7
    
    # Temperature monitoring
    TEMPERATURE_SPIKE_STD_MULTIPLIER = 3.0
    TEMPERATURE_ABSOLUTE_JUMP = 10.0
    TEMPERATURE_MIN_SAMPLES = 5
    
    # Time windows (defaults)
    DEFAULT_ANALYSIS_WINDOW_HOURS = 24
    MIN_ANALYSIS_WINDOW_HOURS = 1
    MAX_ANALYSIS_WINDOW_HOURS = 168


# Database Configuration (centralized pool settings)
class DatabaseConfig:
    """Centralized database configuration."""
    
    # Pool settings
    POOL_SIZE_API = 10  # For API services
    POOL_SIZE_PIPELINE = 20  # For ETL pipelines (higher for bulk operations
    MAX_OVERFLOW_API = 20
    MAX_OVERFLOW_PIPELINE = 40
    
    # Timeouts
    POOL_TIMEOUT = 30
    POOL_RECYCLE = 3600
    
    # Pre-ping
    POOL_PRE_PING = True
    
    @classmethod
    def get_api_pool_settings(cls) -> Dict[str, Any]:
        return {
            "pool_size": cls.POOL_SIZE_API,
            "max_overflow": cls.MAX_OVERFLOW_API,
            "pool_timeout": cls.POOL_TIMEOUT,
            "pool_recycle": cls.POOL_RECYCLE,
            "pool_pre_ping": cls.POOL_PRE_PING,
        }
    
    @classmethod
    def get_pipeline_pool_settings(cls) -> Dict[str, Any]:
        return {
            "pool_size": cls.POOL_SIZE_PIPELINE,
            "max_overflow": cls.MAX_OVERFLOW_PIPELINE,
            "pool_timeout": cls.POOL_TIMEOUT,
            "pool_recycle": cls.POOL_RECYCLE,
            "pool_pre_ping": cls.POOL_PRE_PING,
        }
