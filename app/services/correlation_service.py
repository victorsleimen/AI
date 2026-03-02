"""
RF & Traffic Degradation Correlation Analysis Service

This module implements the correlation analysis from the Jupyter notebook:
- Network degradation detection by network group
- Temporal correlation for equipment/hardware failures
- Hub antenna analysis for alignment issues
- Bidirectional degradation (IB + OB) for antenna misalignment detection
- Root cause classification

Author: BCAI Data Science Team
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum

from sqlalchemy import text
from loguru import logger

from app.core.database import DatabaseManager
from app.core.config import settings
from app.services.base import MLConfig  # Use centralized config for magic numbers


class DegradationLevel(str, Enum):
    """Degradation severity levels."""
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"


class RootCauseType(str, Enum):
    """Types of root causes for degradation."""
    ANTENNA_MISALIGNMENT = "antenna_misalignment"
    EQUIPMENT_FAILURE = "equipment_failure"
    SATELLITE_INTERFERENCE = "satellite_interference"
    ENVIRONMENTAL = "environmental"
    NETWORK_DEGRADATION = "network_degradation"
    HUB_DEGRADATION = "hub_degradation"
    SATELLITE_DEGRADATION = "satellite_degradation"


@dataclass
class DegradationEvent:
    """A detected degradation event."""
    entity_id: int
    entity_name: str
    entity_type: str  # network, hub, satellite, link
    grade: float
    ib_degradation: float
    ob_degradation: float
    ib_instability: float
    ob_instability: float
    timestamp: datetime
    degradation_level: DegradationLevel


@dataclass
class CorrelationResult:
    """Result of correlation analysis."""
    root_cause: RootCauseType
    confidence: float
    affected_entities: List[Dict[str, Any]]
    evidence: List[str]
    recommendations: List[str]
    timestamp: datetime


class RFDegradationCorrelator:
    """
    Main correlator for RF/Traffic degradation analysis.
    
    Implements the logic from the correlation notebook:
    1. Detect network-level degradation -> correlate with equipment/hardware
    2. Detect hub antenna degradation -> correlate with antenna alignment
    3. Detect satellite degradation -> correlate with interference
    4. Detect bidirectional degradation -> antenna misalignment
    """
    
    def __init__(self):
        # Thresholds from settings
        self.CRITICAL_THRESHOLD = settings.grade_critical_threshold
        self.WARNING_THRESHOLD = settings.grade_warning_threshold
        self.IB_DEGRADATION_THRESHOLD = settings.ib_degradation_threshold
        self.OB_DEGRADATION_THRESHOLD = settings.ob_degradation_threshold
        self.INSTABILITY_THRESHOLD = settings.instability_threshold
        
        self.db_manager = DatabaseManager.get_instance(
            "rf_correlation",
            database_url=settings.target_database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
            pool_pre_ping=settings.db_pool_pre_ping
        )

    def get_kpi_history(
        self,
        link_id: int,
        kpi_category: Optional[str] = None,
        kpi_subtype3: Optional[str] = None,
        time_window_hours: int = 24
    ) -> pd.DataFrame:
        """Fetch raw KPI history for a specific link and metric."""
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        params: Dict[str, Any] = {'link_id': link_id, 'start_date': start_date, 'end_date': end_date}
        
        query = """
            SELECT k.timestamp, k.avg as value, e."kpiCategory", e."kpiSubtype1", e."kpiSubtype2", e."kpiSubtype3"
            FROM kpis k
            JOIN entities e ON k."kpiId" = e."kpiId" AND k."deviceId" = e."deviceId"
            WHERE e."linkId" = :link_id
        """
        if kpi_category:
            query += ' AND e."kpiCategory" = :kpi_category'
            params['kpi_category'] = kpi_category
        if kpi_subtype3:
            query += ' AND e."kpiSubtype3" = :kpi_subtype3'
            params['kpi_subtype3'] = kpi_subtype3
            
        query += " AND k.timestamp BETWEEN :start_date AND :end_date ORDER BY k.timestamp ASC"
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), params)
                return pd.DataFrame(result.fetchall(), columns=result.keys())
        except Exception as e:
            logger.error(f"Error fetching KPI history: {str(e)}")
            return pd.DataFrame()

    def detect_rsl_interference(
        self,
        link_id: int,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Requirement: RF outbound EsNo/EbNo/SNR/CNR drop with an increase in RSL 
        -> potential interference case.
        """
        # Fetch RSL trend
        rsl_df = self.get_kpi_history(link_id, kpi_subtype3='RSL', time_window_hours=time_window_hours)
        
        # Fetch RF metrics (SNR, EsNo, etc.)
        rf_metrics = ['SNR', 'EsNo', 'EbNo', 'CNR']
        rf_data = {}
        for metric in rf_metrics:
            df = self.get_kpi_history(link_id, kpi_subtype3=metric, time_window_hours=time_window_hours)
            if not df.empty:
                rf_data[metric] = df

        if rsl_df.empty or not rf_data:
            return {'has_interference': False, 'confidence': 0.0, 'evidence': ["Insufficient data for RSL or RF metrics"]}

        # Analyze trends
        # Simple trend analysis: compare average of first half vs second half of window
        def get_trend(df):
            if len(df) < 4: return 0
            mid = len(df) // 2
            first_half = df.iloc[:mid]['value'].mean()
            second_half = df.iloc[mid:]['value'].mean()
            return second_half - first_half

        rsl_trend = get_trend(rsl_df)
        
        interference_indicators = []
        for metric, df in rf_data.items():
            metric_trend = get_trend(df)
            # Rule: RSL increase (>0) and Metric drop (<0)
            if rsl_trend > 0 and metric_trend < 0:
                interference_indicators.append(f"{metric} dropped ({metric_trend:.2f}) while RSL increased ({rsl_trend:.2f})")

        has_interference = len(interference_indicators) > 0
        # Use centralized MLConfig for magic numbers
        confidence = (
            MLConfig.INTERFERENCE_CONFIDENCE_BASE + 
            (MLConfig.INTERFERENCE_CONFIDENCE_PER_INDICATOR * len(interference_indicators))
        ) if has_interference else 0.0
        
        return {
            'has_interference': has_interference,
            'confidence': min(MLConfig.INTERFERENCE_CONFIDENCE_MAX, confidence),
            'evidence': interference_indicators if has_interference else ["No correlated RSL/RF inverse trends matching interference pattern"],
            'rsl_trend': float(rsl_trend)
        }
    
    def _get_degradation_level(self, grade: float) -> DegradationLevel:
        """Determine degradation level from grade."""
        if grade < self.CRITICAL_THRESHOLD:
            return DegradationLevel.CRITICAL
        elif grade < self.WARNING_THRESHOLD:
            return DegradationLevel.WARNING
        return DegradationLevel.NORMAL
    
    def get_site_grades_with_entities(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        network_ids: Optional[List[int]] = None
    ) -> pd.DataFrame:
        """
        Fetch site grades joined with entity information.
        
        This corresponds to the data loading in the correlation notebook.
        """
        query = """
            SELECT 
                sg."linkId" as link_id,
                sg.timestamp,
                sg.availability,
                sg.ibDegradation as ib_degradation,
                sg.obDegradation as ob_degradation,
                sg.ibInstability as ib_instability,
                sg.obInstability as ob_instability,
                sg.upTime as up_time,
                sg.status,
                sg.performance,
                sg.congestion,
                sg.latency,
                CAST(sg.grade AS FLOAT) as grade,
                e."networkId" as network_id,
                e."networkName" as network_name,
                e."siteId" as site_id,
                e."siteName" as site_name,
                e."siteType" as site_type
            FROM site_grades sg
            LEFT JOIN entities e ON sg."linkId" = e."linkId"
            WHERE 1=1
        """
        params = {}
        
        if start_date:
            query += " AND sg.timestamp >= :start_date"
            params['start_date'] = start_date
        if end_date:
            query += " AND sg.timestamp <= :end_date"
            params['end_date'] = end_date
        if network_ids:
            query += f" AND e.\"networkId\" IN ({','.join(map(str, network_ids))})"
        
        query += " ORDER BY sg.timestamp DESC"
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), params)
                rows = result.fetchall()
                columns = result.keys()
            
            df = pd.DataFrame(rows, columns=columns)
            logger.info(f"Fetched {len(df)} site grade records with entities")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching site grades: {str(e)}")
            return pd.DataFrame()
    
    def detect_network_degradation(
        self,
        network_id: int,
        time_window_hours: int = 24
    ) -> Tuple[List[DegradationEvent], Dict[str, Any]]:
        """
        Detect network-level degradation.
        
        A network degradation is detected when multiple sites/links in the same
        network show elevated degradation patterns.
        
        This correlates with potential equipment/hardware failures.
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        # Get data for this network
        df = self.get_site_grades_with_entities(start_date, end_date, [network_id])
        
        if df.empty:
            logger.warning(f"No data found for network {network_id}")
            return [], {}
        
        # Filter for this network
        network_df = df[df['network_id'] == network_id].copy()
        
        if network_df.empty:
            logger.warning(f"No data for network {network_id}")
            return [], {}
        
        # Detect degradation events
        events = []
        for _, row in network_df.iterrows():
            grade = row.get('grade', 10.0)
            if pd.notna(grade):
                events.append(DegradationEvent(
                    entity_id=int(row['link_id']),
                    entity_name=str(row.get('site_name', row['link_id'])),
                    entity_type='link',
                    grade=float(grade),
                    ib_degradation=float(row.get('ib_degradation', 0) or 0),
                    ob_degradation=float(row.get('ob_degradation', 0) or 0),
                    ib_instability=float(row.get('ib_instability', 0) or 0),
                    ob_instability=float(row.get('ob_instability', 0) or 0),
                    timestamp=row['timestamp'],
                    degradation_level=self._get_degradation_level(grade)
                ))
        
        # Aggregate network-level metrics
        avg_grade = network_df['grade'].mean()
        critical_count = (network_df['grade'] < self.CRITICAL_THRESHOLD).sum()
        warning_count = ((network_df['grade'] >= self.CRITICAL_THRESHOLD) & 
                        (network_df['grade'] < self.WARNING_THRESHOLD)).sum()
        
        summary = {
            'network_id': network_id,
            'total_records': len(network_df),
            'unique_links': network_df['link_id'].nunique(),
            'avg_grade': float(avg_grade) if pd.notna(avg_grade) else 10.0,
            'critical_count': int(critical_count),
            'warning_count': int(warning_count),
            'critical_percentage': float(critical_count / len(network_df) * 100) if len(network_df) > 0 else 0
        }
        
        # Check for temporal correlation (simultaneous failures)
        temporal_correlation = self._detect_temporal_correlation(network_df)
        summary['temporal_correlation'] = temporal_correlation
        
        return events, summary
    
    def _detect_temporal_correlation(
        self,
        network_df: pd.DataFrame
    ) -> Dict[str, Any]:
        """
        Detect simultaneous degradation across multiple sites.
        
        This indicates potential equipment/hardware failure affecting multiple locations.
        From notebook: detect_temporal_correlation function
        """
        if 'timestamp' not in network_df.columns or network_df.empty:
            return {'detected': False, 'events': []}
        
        df = network_df.copy()
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df = df.sort_values('timestamp')
        
        # Round timestamps to hourly buckets
        df['hour'] = df['timestamp'].dt.floor('H')
        
        # Find hours with multiple critical degradations
        hourly_summary = df.groupby('hour').agg({
            'grade': ['count', 'mean', 'min'],
            'link_id': 'nunique',
            'degradation_level': lambda x: sum(1 for v in x if v == DegradationLevel.CRITICAL)
        }).reset_index()
        
        # Flatten column names
        hourly_summary.columns = ['hour', 'measurements', 'avg_grade', 'min_grade', 'unique_links', 'critical_count']
        
        # Identify hours with potential equipment failure
        equipment_failure_hours = hourly_summary[
            (hourly_summary['critical_count'] >= 2) |  # Multiple critical events
            (hourly_summary['avg_grade'] < 6.5)  # Network-wide degradation
        ].sort_values('critical_count', ascending=False)
        
        return {
            'detected': len(equipment_failure_hours) > 0,
            'event_count': len(equipment_failure_hours),
            'max_simultaneous_critical': int(equipment_failure_hours['critical_count'].max()) if len(equipment_failure_hours) > 0 else 0,
            'worst_avg_grade': float(equipment_failure_hours['avg_grade'].min()) if len(equipment_failure_hours) > 0 and len(equipment_failure_hours) > 0 else None
        }
    
    def detect_hub_antenna_degradation(
        self,
        hub_id: int,
        time_window_hours: int = 24
    ) -> Tuple[List[DegradationEvent], Dict[str, Any]]:
        """
        Detect hub antenna degradation.
        
        Hub degradation indicates potential antenna alignment issues or
        equipment problems affecting multiple sites connected to the same hub.
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        # Get data
        df = self.get_site_grades_with_entities(start_date, end_date)
        
        if df.empty:
            return [], {}
        
        # Filter for hub sites
        hub_df = df[(df['site_type'] == 'Hub') & (df['site_id'] == hub_id)].copy()
        
        if hub_df.empty:
            # Try by site_id if no hub type match
            hub_df = df[df['site_id'] == hub_id].copy()
        
        if hub_df.empty:
            return [], {}
        
        # Analyze antenna alignment risk
        events = []
        for _, row in hub_df.iterrows():
            grade = row.get('grade', 10.0)
            if pd.notna(grade):
                events.append(DegradationEvent(
                    entity_id=int(row['link_id']),
                    entity_name=str(row.get('site_name', row['link_id'])),
                    entity_type='hub',
                    grade=float(grade),
                    ib_degradation=float(row.get('ib_degradation', 0) or 0),
                    ob_degradation=float(row.get('ob_degradation', 0) or 0),
                    ib_instability=float(row.get('ib_instability', 0) or 0),
                    ob_instability=float(row.get('ob_instability', 0) or 0),
                    timestamp=row['timestamp'],
                    degradation_level=self._get_degradation_level(grade)
                ))
        
        # Calculate alignment risk score
        avg_ib_instability = hub_df['ib_instability'].mean()
        avg_ob_instability = hub_df['ob_instability'].mean()
        
        alignment_risk = (
            (avg_ib_instability > self.INSTABILITY_THRESHOLD) and 
            (avg_ob_instability > self.INSTABILITY_THRESHOLD)
        )
        
        equipment_risk = (hub_df['ib_degradation'].mean() > self.IB_DEGRADATION_THRESHOLD)
        
        summary = {
            'hub_id': hub_id,
            'total_records': len(hub_df),
            'unique_links': hub_df['link_id'].nunique(),
            'avg_grade': float(hub_df['grade'].mean()) if len(hub_df) > 0 else 10.0,
            'avg_ib_instability': float(avg_ib_instability) if pd.notna(avg_ib_instability) else 0,
            'avg_ob_instability': float(avg_ob_instability) if pd.notna(avg_ob_instability) else 0,
            'alignment_risk': alignment_risk,
            'equipment_risk': equipment_risk
        }
        
        return events, summary
    
    def detect_satellite_degradation(
        self,
        satellite_id: int,
        time_window_hours: int = 24
    ) -> Tuple[List[DegradationEvent], Dict[str, Any]]:
        """
        Detect satellite-level degradation.
        
        Satellite-level degradation may indicate satellite interference
        or underperformance affecting all links using that satellite.
        """
        # For now, this uses network-level detection as a proxy
        # In production, would filter by satellite_id in entities table
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        df = self.get_site_grades_with_entities(start_date, end_date)
        
        if df.empty:
            return [], {}
        
        # Group by network as proxy for satellite
        # In actual implementation, would have satellite_id in entities
        events = []
        network_ids = df['network_id'].unique()
        
        if network_ids:
            # Use first network as proxy
            network_df = df[df['network_id'] == network_ids[0]].copy()
            
            for _, row in network_df.iterrows():
                grade = row.get('grade', 10.0)
                if pd.notna(grade):
                    events.append(DegradationEvent(
                        entity_id=int(row['link_id']),
                        entity_name=str(row.get('site_name', row['link_id'])),
                        entity_type='satellite',
                        grade=float(grade),
                        ib_degradation=float(row.get('ib_degradation', 0) or 0),
                        ob_degradation=float(row.get('ob_degradation', 0) or 0),
                        ib_instability=float(row.get('ib_instability', 0) or 0),
                        ob_instability=float(row.get('ob_instability', 0) or 0),
                        timestamp=row['timestamp'],
                        degradation_level=self._get_degradation_level(grade)
                    ))
        
        summary = {
            'satellite_id': satellite_id,
            'total_records': len(events),
            'affected_links': len(set(e.entity_id for e in events))
        }
        
        return events, summary
    
    def detect_bidirectional_degradation(
        self,
        link_id: int,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Detect bidirectional (IB + OB) degradation.
        
        From notebook: If both RF outbound AND inbound show degradation -> 
        potential antenna misalignment
        
        This is the key method for detecting antenna misalignment at the link level.
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        query = """
            SELECT * FROM site_grades 
            WHERE "linkId" = :link_id 
            AND timestamp BETWEEN :start_date AND :end_date
            ORDER BY timestamp
        """
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(
                    text(query),
                    {'link_id': link_id, 'start_date': start_date, 'end_date': end_date}
                )
                rows = result.fetchall()
                columns = result.keys()
            
            df = pd.DataFrame(rows, columns=columns)
            
            if df.empty:
                return {
                    'link_id': link_id,
                    'is_misaligned': False,
                    'confidence': 0.0,
                    'bidirectional_degradation': False,
                    'evidence': []
                }
            
            # Calculate average metrics
            avg_ib_deg = df['ibDegradation'].mean() or 0
            avg_ob_deg = df['obDegradation'].mean() or 0
            avg_ib_inst = df['ibInstability'].mean() or 0
            avg_ob_inst = df['obInstability'].mean() or 0
            
            # Check for bidirectional degradation
            ib_degraded = avg_ib_deg >= self.IB_DEGRADATION_THRESHOLD
            ob_degraded = avg_ob_deg >= self.OB_DEGRADATION_THRESHOLD
            
            bidirectional = ib_degraded and ob_degraded
            
            # Calculate confidence based on multiple factors
            evidence = []
            confidence = 0.0
            
            if ib_degraded:
                evidence.append(f"High inbound degradation: {avg_ib_deg:.2%}")
                confidence += 0.25
            
            if ob_degraded:
                evidence.append(f"High outbound degradation: {avg_ob_deg:.2%}")
                confidence += 0.25
            
            if bidirectional:
                evidence.append("Both IB and OB show elevated degradation")
                confidence += 0.3
            
            if avg_ib_inst > self.INSTABILITY_THRESHOLD:
                evidence.append(f"High inbound instability: {avg_ib_inst:.2%}")
                confidence += 0.1
            
            if avg_ob_inst > self.INSTABILITY_THRESHOLD:
                evidence.append(f"High outbound instability: {avg_ob_inst:.2%}")
                confidence += 0.1
            
            return {
                'link_id': link_id,
                'is_misaligned': bidirectional and confidence >= 0.5,
                'confidence': min(1.0, confidence),
                'bidirectional_degradation': bidirectional,
                'ib_degradation': float(avg_ib_deg),
                'ob_degradation': float(avg_ob_deg),
                'ib_instability': float(avg_ib_inst),
                'ob_instability': float(avg_ob_inst),
                'evidence': evidence
            }
            
        except Exception as e:
            logger.error(f"Error detecting bidirectional degradation: {str(e)}")
            return {'link_id': link_id, 'error': str(e)}
    
    def classify_root_cause(
        self,
        link_id: int,
        time_window_hours: int = 24
    ) -> CorrelationResult:
        """
        Classify the root cause of degradation for a link.
        
        From notebook: classify_root_cause function
        Uses RF metrics patterns to determine:
        - antenna_misalignment: both IB and OB degraded/unstable
        - equipment_failure: severe inbound degradation
        - satellite_interference: moderate degradation, high congestion
        - environmental: sporadic degradation
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        query = """
            SELECT * FROM site_grades 
            WHERE "linkId" = :link_id 
            AND timestamp BETWEEN :start_date AND :end_date
            ORDER BY timestamp
        """
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(
                    text(query),
                    {'link_id': link_id, 'start_date': start_date, 'end_date': end_date}
                )
                rows = result.fetchall()
                columns = result.keys()
            
            df = pd.DataFrame(rows, columns=columns)
            
            if df.empty:
                return CorrelationResult(
                    root_cause=RootCauseType.ENVIRONMENTAL,
                    confidence=0.0,
                    affected_entities=[],
                    evidence=["No data available"],
                    recommendations=["Check data source"],
                    timestamp=datetime.now()
                )
            
            # Get average metrics
            avg_ib_deg = df['ibDegradation'].mean() or 0
            avg_ob_deg = df['obDegradation'].mean() or 0
            avg_ib_inst = df['ibInstability'].mean() or 0
            avg_ob_inst = df['obInstability'].mean() or 0
            avg_congestion = df['congestion'].mean() or 0
            avg_grade = df['grade'].mean() or 10.0
            
            # Classify root cause (from notebook logic)
            root_cause = RootCauseType.ENVIRONMENTAL
            confidence = 0.5
            evidence = []
            recommendations = []
            
            # Antenna misalignment: both IB and OB degraded/unstable
            if (avg_ib_deg >= self.IB_DEGRADATION_THRESHOLD and avg_ob_deg >= self.OB_DEGRADATION_THRESHOLD) or \
               (avg_ib_inst >= self.INSTABILITY_THRESHOLD and avg_ob_inst >= self.INSTABILITY_THRESHOLD):
                root_cause = RootCauseType.ANTENNA_MISALIGNMENT
                confidence = 0.85
                evidence.append("Bidirectional degradation detected")
                evidence.append(f"IB degradation: {avg_ib_deg:.2%}, OB degradation: {avg_ob_deg:.2%}")
                evidence.append(f"IB instability: {avg_ib_inst:.2%}, OB instability: {avg_ob_inst:.2%}")
                recommendations = [
                    "Schedule antenna alignment inspection",
                    "Verify antenna pointing parameters",
                    "Check for physical obstructions or damage"
                ]
            
            # Equipment failure: severe inbound degradation
            elif avg_ib_deg > 0.5:
                root_cause = RootCauseType.EQUIPMENT_FAILURE
                confidence = 0.80
                evidence.append(f"Severe inbound degradation: {avg_ib_deg:.2%}")
                recommendations = [
                    "Inspect hub equipment for failures",
                    "Check RF chain components",
                    "Verify power levels at the antenna"
                ]
            
            # Satellite interference: moderate degradation, high congestion
            # NEW: Plus specific RSL vs RF metric correlation check
            elif avg_congestion > 0.7:
                interference_check = self.detect_rsl_interference(link_id, time_window_hours)
                
                root_cause = RootCauseType.SATELLITE_INTERFERENCE
                confidence = 0.75
                evidence.append(f"High congestion: {avg_congestion:.2%}")
                evidence.append(f"Moderate degradation: IB {avg_ib_deg:.2%}, OB {avg_ob_deg:.2%}")
                
                if interference_check['has_interference']:
                    confidence = max(confidence, interference_check['confidence'])
                    evidence.extend(interference_check['evidence'])
                
                recommendations = [
                    "Contact satellite operator for status",
                    "Check for known interference events",
                    "Consider frequency coordination"
                ]
            
            # Environmental: sporadic degradation
            else:
                root_cause = RootCauseType.ENVIRONMENTAL
                confidence = 0.6
                evidence.append("Sporadic degradation pattern")
                evidence.append(f"Grade: {avg_grade:.2f}")
                recommendations = [
                    "Monitor for weather-related issues",
                    "Check for temporary obstructions",
                    "Review historical patterns"
                ]
            
            return CorrelationResult(
                root_cause=root_cause,
                confidence=confidence,
                affected_entities=[{
                    'link_id': link_id,
                    'avg_grade': float(avg_grade),
                    'ib_degradation': float(avg_ib_deg),
                    'ob_degradation': float(avg_ob_deg)
                }],
                evidence=evidence,
                recommendations=recommendations,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            logger.error(f"Error classifying root cause: {str(e)}")
            return CorrelationResult(
                root_cause=RootCauseType.ENVIRONMENTAL,
                confidence=0.0,
                affected_entities=[],
                evidence=[f"Error: {str(e)}"],
                recommendations=["Check system logs"],
                timestamp=datetime.now()
            )


def correlate_network_degradation(
    network_id: int,
    time_window_hours: int = 24
) -> Dict[str, Any]:
    """
    Main function to correlate network-level degradation with equipment issues.
    
    From notebook requirement:
    - RF or Traffic degradation on a group of sites belonging to the same network
    - Correlate with possible equipment/hardware degradation/loss
    """
    correlator = RFDegradationCorrelator()
    
    events, summary = correlator.detect_network_degradation(network_id, time_window_hours)
    
    # Determine if equipment failure is likely
    equipment_likelihood = 0.0
    if summary.get('temporal_correlation', {}).get('detected'):
        equipment_likelihood = 0.85
    elif summary.get('critical_percentage', 0) > 20:
        equipment_likelihood = 0.70
    elif summary.get('critical_percentage', 0) > 10:
        equipment_likelihood = 0.50
    
    return {
        'network_id': network_id,
        'degradation_summary': summary,
        'equipment_failure_likelihood': equipment_likelihood,
        'events': [e.__dict__ for e in events],
        'timestamp': datetime.now()
    }


def correlate_hub_degradation(
    hub_id: int,
    time_window_hours: int = 24
) -> Dict[str, Any]:
    """
    Main function to correlate hub antenna degradation with alignment issues.
    
    From notebook requirement:
    - RF or Traffic degradation on a group of sites belonging to the same hub antenna
    - Correlate with possible antenna alignment issue or equipment/hardware degradation/loss
    """
    correlator = RFDegradationCorrelator()
    
    events, summary = correlator.detect_hub_antenna_degradation(hub_id, time_window_hours)
    
    # Determine if alignment issue is likely
    alignment_likelihood = 0.0
    if summary.get('alignment_risk'):
        alignment_likelihood = 0.90
    elif summary.get('equipment_risk'):
        alignment_likelihood = 0.75
    
    return {
        'hub_id': hub_id,
        'degradation_summary': summary,
        'alignment_issue_likelihood': alignment_likelihood,
        'equipment_issue_likelihood': 0.7 if summary.get('equipment_risk') else 0.3,
        'events': [e.__dict__ for e in events],
        'timestamp': datetime.now()
    }


def correlate_satellite_degradation(
    satellite_id: int,
    time_window_hours: int = 24
) -> Dict[str, Any]:
    """
    Main function to correlate satellite degradation with interference.
    
    From notebook requirement:
    - RF or Traffic degradation on a group of sites belonging to the same satellite
    - Correlate with possible interference or satellite underperformance
    """
    correlator = RFDegradationCorrelator()
    
    events, summary = correlator.detect_satellite_degradation(satellite_id, time_window_hours)
    
    return {
        'satellite_id': satellite_id,
        'degradation_summary': summary,
        'interference_likelihood': 0.6 if summary.get('affected_links', 0) > 5 else 0.3,
        'underperformance_likelihood': 0.5,
        'events': [e.__dict__ for e in events],
        'timestamp': datetime.now()
    }


def detect_link_antenna_misalignment(
    link_id: int,
    time_window_hours: int = 24
) -> Dict[str, Any]:
    """
    Main function to detect antenna misalignment from bidirectional degradation.
    
    From notebook requirement:
    - On the same link level if we have RF outbound AND inbound degradation 
      -> potential antenna misalignments
    """
    correlator = RFDegradationCorrelator()
    
    bidirectional_result = correlator.detect_bidirectional_degradation(link_id, time_window_hours)
    root_cause_result = correlator.classify_root_cause(link_id, time_window_hours)
    
    return {
        'link_id': link_id,
        'bidirectional_degradation': bidirectional_result,
        'root_cause': {
            'type': root_cause_result.root_cause.value,
            'confidence': root_cause_result.confidence,
            'evidence': root_cause_result.evidence,
            'recommendations': root_cause_result.recommendations
        },
        'timestamp': datetime.now()
    }
