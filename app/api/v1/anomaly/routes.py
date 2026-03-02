"""
API Routes for Network Anomaly Detection and Diagnosis

Provides endpoints for:
1. RF/Traffic degradation detection
2. Equipment/hardware degradation analysis
3. Antenna misalignment detection
4. Satellite interference detection
5. Correlation analysis (network, hub, satellite)
6. Recommendations for link optimization
"""

from fastapi import APIRouter, HTTPException, Query, status
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, timedelta
from pydantic import BaseModel, Field

from app.services.anomaly_detection import (
    DegradationDetector,
    EquipmentDegradationDetector,
    AntennaMisalignmentDetector,
    SatelliteAnalyzer,
    NetworkDiagnosisEngine,
    run_full_diagnostic,
    DegradationLevel,
    AnomalyType,
    DegradationMetrics
)

from app.services.correlation_service import (
    correlate_network_degradation,
    correlate_hub_degradation,
    correlate_satellite_degradation,
    detect_link_antenna_misalignment,
    RFDegradationCorrelator
)

from app.services.recommendation_service import (
    RecommendationEngine,
    get_link_recommendations,
    RecommendationPriority
)

from app.services.operational_analytics import OperationalAnalyticsService
from loguru import logger


# ============== Request/Response Models ==============

class DegradationRequest(BaseModel):
    """Request model for degradation detection."""
    network_id: Optional[int] = Field(None, description="Network ID to analyze")
    hub_id: Optional[int] = Field(None, description="Hub ID to analyze")
    satellite_id: Optional[int] = Field(None, description="Satellite ID to analyze")
    link_id: Optional[int] = Field(None, description="Specific link ID to analyze")
    time_window_hours: int = Field(24, ge=1, le=168, description="Analysis time window in hours")


class DegradationResponse(BaseModel):
    """Response model for degradation detection."""
    status: str
    analysis_type: str
    results: List[dict]
    summary: dict
    timestamp: datetime


class DiagnosisRequest(BaseModel):
    """Request model for full diagnosis."""
    network_id: Optional[int] = Field(None, description="Network ID to diagnose")
    link_id: Optional[int] = Field(None, description="Specific link ID to diagnose")
    time_window_hours: int = Field(24, ge=1, le=168, description="Analysis time window")


class DiagnosisResponse(BaseModel):
    """Response model for diagnosis."""
    status: str
    diagnosis: dict
    timestamp: datetime


class AntennaMisalignmentRequest(BaseModel):
    """Request model for antenna misalignment detection."""
    link_id: int = Field(..., description="Link ID to analyze")
    time_window_hours: int = Field(24, ge=1, le=168, description="Analysis time window")


class AntennaMisalignmentResponse(BaseModel):
    """Response model for antenna misalignment."""
    is_misaligned: bool
    confidence: float
    evidence: List[str]
    ib_degradation: float
    ob_degradation: float
    recommendations: List[str]
    timestamp: datetime


class SatelliteAnalysisRequest(BaseModel):
    """Request model for satellite analysis."""
    satellite_id: int = Field(..., description="Satellite ID to analyze")
    analysis_type: str = Field(..., description="Type: 'interference' or 'underperformance'")
    time_window_hours: int = Field(24, ge=1, le=168)


class SatelliteAnalysisResponse(BaseModel):
    """Response model for satellite analysis."""
    satellite_id: int
    analysis_type: str
    has_issue: bool
    confidence: float
    details: dict
    recommendations: List[str]
    timestamp: datetime


class EquipmentHealthRequest(BaseModel):
    """Request model for equipment health analysis."""
    network_id: Optional[int] = Field(None, description="Network ID")
    link_id: Optional[int] = Field(None, description="Specific link ID")
    time_window_hours: int = Field(24, ge=1, le=168)


class EquipmentHealthResponse(BaseModel):
    """Response model for equipment health."""
    status: str
    links_analyzed: int
    issues_found: List[dict]
    timestamp: datetime


# ============== Correlation Request/Response Models ==============

class CorrelationNetworkRequest(BaseModel):
    """Request for network correlation analysis."""
    network_id: int = Field(..., description="Network ID to analyze")
    time_window_hours: int = Field(24, ge=1, le=168, description="Analysis time window")


class CorrelationHubRequest(BaseModel):
    """Request for hub antenna correlation analysis."""
    hub_id: int = Field(..., description="Hub ID to analyze")
    time_window_hours: int = Field(24, ge=1, le=168, description="Analysis time window")


class CorrelationSatelliteRequest(BaseModel):
    """Request for satellite correlation analysis."""
    satellite_id: int = Field(..., description="Satellite ID to analyze")
    time_window_hours: int = Field(24, ge=1, le=168, description="Analysis time window")


class CorrelationLinkMisalignmentRequest(BaseModel):
    """Request for link-level antenna misalignment detection."""
    link_id: int = Field(..., description="Link ID to analyze")
    time_window_hours: int = Field(24, ge=1, le=168, description="Analysis time window")


# ============== Recommendation Request/Response Models ==============

class RecommendationRequest(BaseModel):
    """Request for link recommendations."""
    network_id: Optional[int] = Field(None, description="Network ID to filter")
    customer_id: Optional[int] = Field(None, description="Customer ID to filter")
    min_priority: str = Field("low", description="Minimum priority level")


class LinkRecommendation(BaseModel):
    """Response for a single link recommendation."""
    link_id: int
    link_name: str
    network_name: str
    current_grade: float
    priority: str
    reasons: List[str]
    recommended_actions: List[str]


class OperationalAnalyticsResponse(BaseModel):
    """Response for operational analytics."""
    status: str
    results: Any
    timestamp: datetime


class RecommendationResponse(BaseModel):
    """Response for recommendations."""
    status: str
    total_recommendations: int
    recommendations: List[dict]
    timestamp: datetime


# ============== API Router ==============

router = APIRouter(prefix="/anomaly", tags=["Anomaly Detection"])


# ============== Degradation Detection Endpoints ==============

@router.post(
    "/degradation/network", 
    response_model=DegradationResponse,
    summary="Detect Network Degradation",
    description="Analyze RF and Traffic metrics at the network level to identify wide-spread degradation patterns."
)
async def detect_network_degradation(request: DegradationRequest):
    """
    Detect RF/Traffic degradation at network level.
    
    Identifies network-wide degradation patterns that may indicate:
    - Equipment/hardware issues
    - Network congestion
    - Infrastructure problems
    """
    if not request.network_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="network_id is required"
        )
    
    try:
        detector = DegradationDetector()
        results = detector.detect_network_degradation(
            network_id=request.network_id,
            time_window_hours=request.time_window_hours
        )
        
        # Count degradation levels
        summary = {
            'total_links': len(results),
            'critical': len([r for r in results if r.degradation_level == DegradationLevel.CRITICAL]),
            'high': len([r for r in results if r.degradation_level == DegradationLevel.HIGH]),
            'medium': len([r for r in results if r.degradation_level == DegradationLevel.MEDIUM]),
            'low': len([r for r in results if r.degradation_level == DegradationLevel.LOW]),
            'normal': len([r for r in results if r.degradation_level == DegradationLevel.NORMAL])
        }
        
        return DegradationResponse(
            status="success",
            analysis_type="network_degradation",
            results=[r.__dict__ for r in results],
            summary=summary,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        logger.error(f"Error detecting network degradation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


@router.post(
    "/degradation/hub", 
    response_model=DegradationResponse,
    summary="Detect Hub Degradation",
    description="Identify performance issues related specifically to hub antenna systems and alignment."
)
async def detect_hub_degradation(request: DegradationRequest):
    """
    Detect RF/Traffic degradation at hub antenna level.
    
    Identifies hub-level degradation that may indicate:
    - Antenna alignment issues
    - Equipment/hardware degradation
    - Hub antenna problems
    """
    if not request.hub_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="hub_id is required"
        )
    
    try:
        detector = DegradationDetector()
        results = detector.detect_hub_degradation(
            hub_id=request.hub_id,
            time_window_hours=request.time_window_hours
        )
        
        summary = {
            'total_links': len(results),
            'affected': len([r for r in results if r.degradation_level != DegradationLevel.NORMAL])
        }
        
        return DegradationResponse(
            status="success",
            analysis_type="hub_degradation",
            results=[r.__dict__ for r in results],
            summary=summary,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


@router.post(
    "/degradation/satellite", 
    response_model=DegradationResponse,
    summary="Detect Satellite Degradation",
    description="Analyze performance metrics for links on a specific satellite to identify transponder or coverage issues."
)
async def detect_satellite_degradation(request: DegradationRequest):
    """
    Detect RF/Traffic degradation at satellite level.
    
    Identifies satellite-level degradation that may indicate:
    - Satellite interference
    - Satellite underperformance
    - Transponder issues
    """
    if not request.satellite_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="satellite_id is required"
        )
    
    try:
        detector = DegradationDetector()
        results = detector.detect_satellite_degradation(
            satellite_id=request.satellite_id,
            time_window_hours=request.time_window_hours
        )
        
        summary = {
            'total_links': len(results),
            'affected': len([r for r in results if r.degradation_level != DegradationLevel.NORMAL])
        }
        
        return DegradationResponse(
            status="success",
            analysis_type="satellite_degradation",
            results=[r.__dict__ for r in results],
            summary=summary,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


# ============== Antenna Misalignment Endpoints ==============

@router.post(
    "/antenna/misalignment", 
    response_model=AntennaMisalignmentResponse,
    summary="Detect Link Antenna Misalignment",
    description="Correlate inbound and outbound degradation to identify potential antenna pointing issues for a specific link."
)
async def detect_antenna_misalignment(request: AntennaMisalignmentRequest):
    """
    Detect potential antenna misalignment.
    
    Analyzes both inbound and outbound degradation patterns to identify
    antenna misalignment issues. High confidence indicates both directions
    show correlated degradation patterns.
    
    Rule: If RF outbound AND inbound both show degradation -> potential antenna misalignment
    """
    try:
        detector = AntennaMisalignmentDetector()
        result = detector.detect_misalignment(
            link_id=request.link_id,
            time_window_hours=request.time_window_hours
        )
        
        # Generate recommendations
        recommendations = []
        if result.get('is_misaligned'):
            recommendations = [
                "Schedule antenna alignment inspection",
                "Verify antenna pointing parameters",
                "Check for physical obstructions or damage",
                "Review wind load and structural integrity",
                "Consider environmental factors (temperature, humidity)"
            ]
        
        return AntennaMisalignmentResponse(
            is_misaligned=result.get('is_misaligned', False),
            confidence=result.get('confidence', 0.0),
            evidence=result.get('evidence', []),
            ib_degradation=result.get('ib_degradation', 0.0),
            ob_degradation=result.get('ob_degradation', 0.0),
            recommendations=recommendations,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


@router.post(
    "/antenna/batch-scan",
    summary="Batch Scan Antenna Misalignment",
    description="Scan all links within a network to identify those with horizontal/vertical pointing anomalies."
)
async def scan_antenna_misalignment(
    network_id: int = Query(..., description="Network ID to scan"),
    time_window_hours: int = Query(24, ge=1, le=168),
    min_confidence: float = Query(0.5, ge=0.0, le=1.0)
):
    """
    Scan all links in a network for antenna misalignment issues.
    
    Returns only links with confidence above min_confidence threshold.
    """
    try:
        detector = AntennaMisalignmentDetector()
        engine = NetworkDiagnosisEngine()
        
        # Get network diagnosis
        diagnosis = engine.diagnose_network(network_id, time_window_hours)
        
        # Filter for potential misalignment
        affected = []
        for detail in diagnosis.get('details', []):
            if detail.get('anomaly_score', 0) > (1 - min_confidence):
                affected.append(detail)
        
        return {
            "status": "success",
            "network_id": network_id,
            "total_affected": len(affected),
            "threshold": min_confidence,
            "links": affected,
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scan failed: {str(e)}"
        )


# ============== Satellite Analysis Endpoints ==============

@router.post(
    "/satellite/interference", 
    response_model=SatelliteAnalysisResponse,
    summary="Detect Satellite Interference",
    description="Identify external noise or overlapping signal interference affecting satellite reception."
)
async def detect_satellite_interference(request: SatelliteAnalysisRequest):
    """
    Detect potential satellite interference.
    
    Identifies interference patterns across all links using a specific satellite.
    """
    try:
        analyzer = SatelliteAnalyzer()
        result = analyzer.detect_interference(
            satellite_id=request.satellite_id,
            time_window_hours=request.time_window_hours
        )
        
        recommendations = []
        if result.get('has_interference'):
            recommendations = [
                "Contact satellite operator for status update",
                "Check for known interference events",
                "Verify uplink station equipment",
                "Consider frequency coordination"
            ]
        
        return SatelliteAnalysisResponse(
            satellite_id=request.satellite_id,
            analysis_type="interference",
            has_issue=result.get('has_interference', False),
            confidence=result.get('confidence', 0.0),
            details=result,
            recommendations=recommendations,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


@router.post(
    "/satellite/underperformance", 
    response_model=SatelliteAnalysisResponse,
    summary="Detect Satellite Underperformance",
    description="Analyze if a satellite is meeting its expected throughput and availability service levels."
)
async def detect_satellite_underperformance(request: SatelliteAnalysisRequest):
    """
    Detect satellite underperformance.
    
    Identifies consistent degradation patterns indicating satellite issues.
    """
    try:
        analyzer = SatelliteAnalyzer()
        result = analyzer.detect_underperformance(
            satellite_id=request.satellite_id,
            time_window_hours=request.time_window_hours
        )
        
        recommendations = []
        if result.get('is_underperforming'):
            recommendations = [
                "Contact satellite operator",
                "Monitor transponder health",
                "Consider traffic rerouting",
                "Evaluate backup satellite options"
            ]
        
        return SatelliteAnalysisResponse(
            satellite_id=request.satellite_id,
            analysis_type="underperformance",
            has_issue=result.get('is_underperforming', False),
            confidence=result.get('confidence', 0.0),
            details=result,
            recommendations=recommendations,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


# ============== Equipment Health Endpoints ==============

@router.post(
    "/equipment/health", 
    response_model=EquipmentHealthResponse,
    summary="Analyze Equipment Health",
    description="Verify hardware-specific metrics to identify failing modems, BUCs, or LNBs."
)
async def analyze_equipment_health(request: EquipmentHealthRequest):
    """
    Analyze equipment/hardware health.
    
    Detects potential hardware degradation by analyzing:
    - KPI variance patterns
    - Signal fluctuation patterns
    - Historical performance trends
    """
    try:
        detector = EquipmentDegradationDetector()
        
        issues = detector.analyze_equipment_health(
            network_id=request.network_id,
            time_window_hours=request.time_window_hours
        )
        
        return EquipmentHealthResponse(
            status="success",
            links_analyzed=len(issues),
            issues_found=issues,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


# ============== Correlation Analysis Endpoints (From Notebooks) ==============

@router.post(
    "/correlation/network",
    summary="Correlate Network Degradation",
    description="Identify network-wide issues by correlating degradation across multiple hubs or satellites."
)
async def correlate_network(request: CorrelationNetworkRequest):
    """
    Correlate network-level RF/Traffic degradation with equipment/hardware issues.
    
    Analyzes degradation patterns across all sites in a network to identify:
    - Network-wide degradation events indicating equipment failure
    - Temporal correlation of failures
    - Equipment/hardware degradation likelihood
    
    Requirement: RF or Traffic degradation on a group of sites belonging to the same network
    -> Correlate with possible equipment/hardware degradation/loss
    """
    try:
        result = correlate_network_degradation(
            network_id=request.network_id,
            time_window_hours=request.time_window_hours
        )
        
        return {
            "status": "success",
            "analysis_type": "network_correlation",
            "network_id": request.network_id,
            "degradation_summary": result.get('degradation_summary', {}),
            "equipment_failure_likelihood": result.get('equipment_failure_likelihood', 0),
            "events_count": len(result.get('events', [])),
            "temporal_correlation": result.get('degradation_summary', {}).get('temporal_correlation', {}),
            "timestamp": result.get('timestamp')
        }
        
    except Exception as e:
        logger.error(f"Error in network correlation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Correlation analysis failed: {str(e)}"
        )


@router.post(
    "/correlation/hub",
    summary="Correlate Hub Degradation",
    description="Analyze sites sharing a hub antenna to distinguish between individual equipment failure and common-mode antenna/alignment issues."
)
async def correlate_hub(request: CorrelationHubRequest):
    """
    Correlate hub antenna RF/Traffic degradation with alignment/hardware issues.
    
    Analyzes degradation patterns for sites connected to the same hub antenna:
    - Hub antenna instability indicating alignment issues
    - Equipment degradation likelihood
    
    Requirement: RF or Traffic degradation on a group of sites belonging to the same hub antenna
    -> Correlate with possible antenna alignment issue or equipment/hardware degradation/loss
    """
    try:
        result = correlate_hub_degradation(
            hub_id=request.hub_id,
            time_window_hours=request.time_window_hours
        )
        
        return {
            "status": "success",
            "analysis_type": "hub_correlation",
            "hub_id": request.hub_id,
            "degradation_summary": result.get('degradation_summary', {}),
            "alignment_issue_likelihood": result.get('alignment_issue_likelihood', 0),
            "equipment_issue_likelihood": result.get('equipment_issue_likelihood', 0),
            "events_count": len(result.get('events', [])),
            "timestamp": result.get('timestamp')
        }
        
    except Exception as e:
        logger.error(f"Error in hub correlation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Correlation analysis failed: {str(e)}"
        )


@router.post(
    "/correlation/satellite",
    summary="Correlate Satellite Degradation",
    description="Analyze sites sharing a satellite transponder to identify wide-area interference or payload performance issues."
)
async def correlate_satellite(request: CorrelationSatelliteRequest):
    """
    Correlate satellite-level RF/Traffic degradation with interference/performance.
    
    Analyzes degradation patterns for sites using the same satellite:
    - Satellite interference detection
    - Satellite underperformance indicators
    
    Requirement: RF or Traffic degradation on a group of sites belonging to the same satellite
    -> Correlate with possible interference or satellite underperformance
    """
    try:
        result = correlate_satellite_degradation(
            satellite_id=request.satellite_id,
            time_window_hours=request.time_window_hours
        )
        
        return {
            "status": "success",
            "analysis_type": "satellite_correlation",
            "satellite_id": request.satellite_id,
            "degradation_summary": result.get('degradation_summary', {}),
            "interference_likelihood": result.get('interference_likelihood', 0),
            "underperformance_likelihood": result.get('underperformance_likelihood', 0),
            "events_count": len(result.get('events', [])),
            "timestamp": result.get('timestamp')
        }
        
    except Exception as e:
        logger.error(f"Error in satellite correlation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Correlation analysis failed: {str(e)}"
        )


@router.post(
    "/correlation/link/misalignment",
    summary="Advanced Link Misalignment Check",
    description="Performs cross-metric correlation (RF vs Traffic) to confirm antenna pointing errors for a single link."
)
async def correlate_link_misalignment(request: CorrelationLinkMisalignmentRequest):
    """
    Detect antenna misalignment from bidirectional RF degradation.
    
    Analyzes both inbound (IB) and outbound (OB) RF degradation on a single link:
    - If both IB AND OB show degradation -> potential antenna misalignment
    
    Requirement: On the same link level if we have RF outbound AND inbound degradation 
    -> potential antenna misalignments
    """
    try:
        result = detect_link_antenna_misalignment(
            link_id=request.link_id,
            time_window_hours=request.time_window_hours
        )
        
        bidirectional = result.get('bidirectional_degradation', {})
        
        return {
            "status": "success",
            "analysis_type": "link_misalignment_correlation",
            "link_id": request.link_id,
            "is_misaligned": bidirectional.get('is_misaligned', False),
            "confidence": bidirectional.get('confidence', 0),
            "bidirectional_degradation": bidirectional.get('bidirectional_degradation', False),
            "ib_degradation": bidirectional.get('ib_degradation', 0),
            "ob_degradation": bidirectional.get('ob_degradation', 0),
            "ib_instability": bidirectional.get('ib_instability', 0),
            "ob_instability": bidirectional.get('ob_instability', 0),
            "evidence": bidirectional.get('evidence', []),
            "root_cause": result.get('root_cause', {}),
            "timestamp": result.get('timestamp')
        }
        
    except Exception as e:
        logger.error(f"Error in link misalignment detection: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


# ============== Recommendation Endpoints (From Notebook) ==============

@router.post(
    "/recommendations/link/{link_id}",
    summary="Get Link Recommendation",
    description="Identify optimization opportunities for a specific link using the gradient boosting recommendation model."
)
async def get_recommendation_for_link(link_id: int):
    """
    Get recommendations for a specific link.
    
    Uses the recommendation model to identify if the link needs optimization
    and provides actionable recommendations.
    """
    try:
        result = get_link_recommendations(link_id)
        
        return {
            "status": "success",
            "link_id": link_id,
            "recommendation": result,
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        logger.error(f"Error getting recommendation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Recommendation failed: {str(e)}"
        )


@router.post(
    "/recommendations/network/{network_id}",
    summary="Get Network Recommendations",
    description="Generate a prioritized list of performance optimizations for all links within a specific network."
)
async def get_network_recommendations(
    network_id: int,
    min_priority: str = Query("low", description="Minimum priority: low, medium, high, critical")
):
    """
    Get recommendations for all links in a network.
    
    Returns prioritized recommendations based on the recommendation model.
    """
    try:
        engine = RecommendationEngine()
        
        # Convert priority string to enum
        priority_map = {
            'low': RecommendationPriority.LOW,
            'medium': RecommendationPriority.MEDIUM,
            'high': RecommendationPriority.HIGH,
            'critical': RecommendationPriority.CRITICAL
        }
        priority = priority_map.get(min_priority.lower(), RecommendationPriority.LOW)
        
        recommendations = engine.generate_recommendations(
            network_id=network_id,
            min_priority=priority
        )
        
        return {
            "status": "success",
            "network_id": network_id,
            "total_recommendations": len(recommendations),
            "recommendations": [
                {
                    "link_id": r.link_id,
                    "link_name": r.link_name,
                    "network_name": r.network_name,
                    "current_grade": r.current_grade,
                    "priority": r.priority.value,
                    "confidence": r.confidence,
                    "reasons": r.reasons,
                    "recommended_actions": r.recommended_actions
                }
                for r in recommendations
            ],
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        logger.error(f"Error getting network recommendations: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Recommendation failed: {str(e)}"
        )


@router.get(
    "/recommendations/customer/{customer_id}/improvement-plan",
    summary="Get Customer Improvement Plan",
    description="Generate a high-level strategic plan for network improvements across all service areas for a customer."
)
async def get_customer_improvement_plan(
    customer_id: int,
    network_id: Optional[int] = Query(None, description="Optional network ID to filter")
):
    """
    Get comprehensive improvement plan for a customer.
    
    Returns prioritized improvement recommendations across all networks.
    """
    try:
        engine = RecommendationEngine()
        
        result = engine.get_improvement_plan(
            customer_id=customer_id,
            network_id=network_id
        )
        
        return {
            "status": "success",
            "customer_id": customer_id,
            "improvement_plan": result,
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        logger.error(f"Error getting improvement plan: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Improvement plan failed: {str(e)}"
        )


# ============== Full Diagnosis Endpoints ==============

@router.post(
    "/diagnose", 
    response_model=DiagnosisResponse,
    summary="Full Network/Link Diagnosis",
    description="Execute a comprehensive diagnostic suite combining all anomaly detection and correlation modules."
)
async def run_diagnosis(request: DiagnosisRequest):
    """
    Run complete network diagnosis.
    
    Provides comprehensive analysis including:
    - Network-level degradation
    - Equipment health
    - Antenna alignment
    - Satellite status
    """
    if not request.network_id and not request.link_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either network_id or link_id is required"
        )
    
    try:
        result = run_full_diagnostic(
            network_id=request.network_id,
            link_id=request.link_id,
            time_window_hours=request.time_window_hours
        )
        
        return DiagnosisResponse(
            status="success",
            diagnosis=result,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Diagnosis failed: {str(e)}"
        )


@router.get(
    "/summary/{network_id}",
    summary="Get Network Health Summary",
    description="Retrieve a succinct overview of network health, including the percentage of affected links."
)
async def get_network_summary(
    network_id: int,
    time_window_hours: int = Query(24, ge=1, le=168)
):
    """
    Get network health summary.
    
    Quick overview of network health status.
    """
    try:
        engine = NetworkDiagnosisEngine()
        summary = engine.diagnose_network(network_id, time_window_hours)
        
        return {
            "status": "success",
            "network_id": network_id,
            "summary": {
                "total_links": summary.get('total_links', 0),
                "affected_links": summary.get('affected_links', 0),
                "health_percentage": (
                    (summary.get('total_links', 0) - summary.get('affected_links', 0)) /
                    max(1, summary.get('total_links', 1)) * 100
                ),
                "degradation_breakdown": summary.get('degradation_summary', {})
            },
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get summary: {str(e)}"
        )


# ============== Operational Analytics Endpoints ==============

@router.post(
    "/analytics/interference/{link_id}",
    response_model=OperationalAnalyticsResponse,
    summary="Detailed Interference Analysis",
    description="Analyze correlation between RSL increases and RF metric (EsNo, SNR, etc.) drops to identify external interference."
)
async def analyze_rsl_interference(link_id: int, time_window_hours: int = 24):
    """
    Detailed interference analysis for a link.
    """
    try:
        correlator = RFDegradationCorrelator()
        result = correlator.detect_rsl_interference(link_id, time_window_hours)
        return OperationalAnalyticsResponse(
            status="success",
            results=result,
            timestamp=datetime.now()
        )
    except Exception as e:
        logger.error(f"Error in RSL interference analysis: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/analytics/traffic-trends/{network_id}",
    response_model=OperationalAnalyticsResponse,
    summary="Analyze Traffic Trends",
    description="Identify significant shifts in traffic volume not directly correlated with VSAT KPI changes."
)
async def analyze_traffic_trends(network_id: int):
    try:
        service = OperationalAnalyticsService()
        result = service.analyze_traffic_trends(network_id)
        return OperationalAnalyticsResponse(
            status="success",
            results=result,
            timestamp=datetime.now()
        )
    except Exception as e:
        logger.error(f"Error in traffic trend analysis: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/analytics/capacity-prediction/{network_id}",
    response_model=OperationalAnalyticsResponse,
    summary="Predict Capacity Needs",
    description="Predict future congestion and capacity requirements based on traffic trends and current congestion indices."
)
async def predict_capacity_needs(network_id: int):
    try:
        service = OperationalAnalyticsService()
        result = service.predict_capacity_needs(network_id)
        return OperationalAnalyticsResponse(
            status="success",
            results=result,
            timestamp=datetime.now()
        )
    except Exception as e:
        logger.error(f"Error in capacity prediction: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/analytics/equipment-temperature/{network_id}",
    response_model=OperationalAnalyticsResponse,
    summary="Hardware Temperature Monitoring",
    description="Detect sudden spikes in equipment temperature that may indicate hardware stress or impending failure."
)
async def monitor_equipment_temperature(network_id: int):
    try:
        service = OperationalAnalyticsService()
        result = service.detect_temperature_spikes(network_id)
        return OperationalAnalyticsResponse(
            status="success",
            results=result,
            timestamp=datetime.now()
        )
    except Exception as e:
        logger.error(f"Error in temperature monitoring: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ============== Entity Lookup Endpoints ==============

from sqlalchemy.orm import Session
from app.core.database import DatabaseManager
from app.core.config import settings
from app.models.models import Entities


def get_entities_db_manager():
    """Get database manager for entities lookup."""
    return DatabaseManager.get_instance(
        "entities_lookup",
        database_url=settings.target_database_url,
        pool_size=5,
        max_overflow=10
    )


@router.get(
    "/entities/customers",
    summary="Get All Customers",
    description="Get list of all customers with ID and Name"
)
async def get_customers():
    """Get all customers from the entities table."""
    try:
        db_manager = get_entities_db_manager()
        with db_manager.get_session() as session:
            results = session.query(
                Entities.customerId,
                Entities.customerName
            ).distinct().order_by(Entities.customerName).all()
        
        customers = [
            {"customer_id": r[0], "customer_name": r[1]}
            for r in results if r[0] is not None
        ]
        return {"status": "success", "customers": customers}
    except Exception as e:
        logger.error(f"Error fetching customers: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/entities/networks",
    summary="Get Networks by Customer",
    description="Get all networks for a specific customer"
)
async def get_networks(customer_id: int = Query(..., description="Customer ID")):
    """Get all networks for a specific customer."""
    try:
        db_manager = get_entities_db_manager()
        with db_manager.get_session() as session:
            results = session.query(
                Entities.networkId,
                Entities.networkName
            ).filter(
                Entities.customerId == customer_id
            ).distinct().order_by(Entities.networkName).all()
        
        networks = [
            {"network_id": r[0], "network_name": r[1]}
            for r in results if r[0] is not None
        ]
        return {"status": "success", "networks": networks}
    except Exception as e:
        logger.error(f"Error fetching networks: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/entities/sites",
    summary="Get Sites by Network",
    description="Get all sites for a specific network"
)
async def get_sites(
    customer_id: int = Query(..., description="Customer ID"),
    network_id: int = Query(..., description="Network ID")
):
    """Get all sites for a specific network."""
    try:
        db_manager = get_entities_db_manager()
        with db_manager.get_session() as session:
            results = session.query(
                Entities.siteId,
                Entities.siteName,
                Entities.customerId,
                Entities.customerName
            ).filter(
                Entities.customerId == customer_id,
                Entities.networkId == network_id
            ).distinct().order_by(Entities.siteName).all()
        
        sites = [
            {
                "site_id": r[0], 
                "site_name": r[1],
                "customer_id": r[2],
                "customer_name": r[3]
            }
            for r in results if r[0] is not None
        ]
        return {"status": "success", "sites": sites}
    except Exception as e:
        logger.error(f"Error fetching sites: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/entities/links",
    summary="Get Links by Customer",
    description="Get all links for a specific customer"
)
async def get_links(customer_id: int = Query(..., description="Customer ID")):
    """Get all links for a specific customer."""
    try:
        db_manager = get_entities_db_manager()
        with db_manager.get_session() as session:
            results = session.query(
                Entities.linkId,
                Entities.linkName
            ).filter(
                Entities.customerId == customer_id
            ).distinct().order_by(Entities.linkName).all()
        
        links = [
            {"link_id": r[0], "link_name": r[1]}
            for r in results if r[0] is not None
        ]
        return {"status": "success", "links": links}
    except Exception as e:
        logger.error(f"Error fetching links: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
