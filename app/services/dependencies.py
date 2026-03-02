"""
Dependency Injection for BCAI Services

Provides FastAPI dependency injection functions for service classes.
This improves testability and reduces coupling between components.
"""

from functools import lru_cache
from typing import Generator, Optional

from app.services.anomaly_detection import (
    DegradationDetector,
    EquipmentDegradationDetector,
    AntennaMisalignmentDetector,
    SatelliteAnalyzer,
    NetworkDiagnosisEngine,
)
from app.services.correlation_service import RFDegradationCorrelator
from app.services.recommendation_service import RecommendationEngine
from app.services.operational_analytics import OperationalAnalyticsService
from app.services.model_management import ModelManager
from loguru import logger


# ============== Model Manager Dependencies ==============

@lru_cache(maxsize=1)
def get_model_manager() -> ModelManager:
    """
    Get cached ModelManager instance.
    
    Uses LRU cache to ensure only one instance exists throughout
    the application lifetime, improving performance for model loading.
    """
    logger.info("Initializing ModelManager (cached)")
    return ModelManager()


# ============== Anomaly Detection Dependencies ==============

def get_degradation_detector() -> DegradationDetector:
    """Get DegradationDetector instance."""
    return DegradationDetector()


def get_equipment_detector() -> EquipmentDegradationDetector:
    """Get EquipmentDegradationDetector instance."""
    return EquipmentDegradationDetector()


def get_antenna_detector() -> AntennaMisalignmentDetector:
    """Get AntennaMisalignmentDetector instance."""
    return AntennaMisalignmentDetector()


def get_satellite_analyzer() -> SatelliteAnalyzer:
    """Get SatelliteAnalyzer instance."""
    return SatelliteAnalyzer()


def get_network_diagnosis_engine() -> NetworkDiagnosisEngine:
    """Get NetworkDiagnosisEngine instance."""
    return NetworkDiagnosisEngine()


# ============== Correlation Service Dependencies ==============

def get_rf_correlator() -> RFDegradationCorrelator:
    """Get RFDegradationCorrelator instance."""
    return RFDegradationCorrelator()


# ============== Recommendation Service Dependencies ==============

@lru_cache(maxsize=1)
def get_recommendation_engine() -> RecommendationEngine:
    """
    Get cached RecommendationEngine instance.
    
    The engine caches ML models internally, so we also cache
    the engine instance to avoid reloading models on every request.
    """
    logger.info("Initializing RecommendationEngine (cached)")
    return RecommendationEngine()


# ============== Operational Analytics Dependencies ==============

def get_operational_analytics_service() -> OperationalAnalyticsService:
    """Get OperationalAnalyticsService instance."""
    return OperationalAnalyticsService()


# ============== Combined Health Check ==============

def check_all_services() -> dict:
    """
    Check health of all service dependencies.
    
    Returns:
        Dictionary with health status of each service
    """
    results = {
        "model_manager": False,
        "recommendation_engine": False,
        "rf_correlator": False,
    }
    
    try:
        # Check ModelManager
        mm = get_model_manager()
        models = mm.list_models()
        results["model_manager"] = True
        results["models_available"] = list(models.keys())
    except Exception as e:
        logger.error(f"ModelManager health check failed: {e}")
        results["model_manager_error"] = str(e)
    
    try:
        # Check RecommendationEngine
        engine = get_recommendation_engine()
        results["recommendation_engine"] = engine.model is not None
    except Exception as e:
        logger.error(f"RecommendationEngine health check failed: {e}")
        results["recommendation_engine_error"] = str(e)
    
    try:
        # Check RFDegradationCorrelator
        correlator = get_rf_correlator()
        results["rf_correlator"] = True
    except Exception as e:
        logger.error(f"RFDegradationCorrelator health check failed: {e}")
        results["rf_correlator_error"] = str(e)
    
    return results
