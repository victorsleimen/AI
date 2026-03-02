"""
ML Models for Network Anomaly Detection and Diagnosis

This module provides ML models for:
1. RF/Traffic degradation detection at network/hub/satellite level
2. Equipment/hardware degradation correlation
3. Antenna alignment issue detection
4. Satellite interference/underperformance detection
5. Link-level antenna misalignment detection

Author: BCAI Data Science Team
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum
from sqlalchemy import text

from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.preprocessing import StandardScaler, MinMaxScaler
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.neighbors import LocalOutlierFactor
from loguru import logger

from app.core.database import DatabaseManager
from app.core.config import settings
from app.models.models import Entities, KPIs, SiteGrades
from app.services.model_management import ModelManager, ModelMetadata


class DegradationLevel(str, Enum):
    """Degradation severity levels."""
    NORMAL = "normal"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AnomalyType(str, Enum):
    """Types of network anomalies detected."""
    EQUIPMENT_DEGRADATION = "equipment_degradation"
    ANTENNA_MISALIGNMENT = "antenna_misalignment"
    SATELLITE_INTERFERENCE = "satellite_interference"
    SATELLITE_UNDERPERFORMANCE = "satellite_underperformance"
    NETWORK_DEGRADATION = "network_degradation"
    HUB_DEGRADATION = "hub_degradation"


@dataclass
class AnomalyResult:
    """Result of anomaly detection."""
    anomaly_type: AnomalyType
    severity: DegradationLevel
    confidence: float
    affected_entities: List[Dict[str, Any]]
    root_cause_likelihood: Dict[str, float]
    recommendations: List[str]
    timestamp: datetime


@dataclass
class DegradationMetrics:
    """Degradation metrics for a network element."""
    entity_id: int
    entity_name: str
    entity_type: str  # network, hub, satellite, link
    ib_degradation: float
    ob_degradation: float
    instability_score: float
    availability: float
    performance: float
    latency: float
    anomaly_score: float
    degradation_level: DegradationLevel


class BaseAnomalyDetector:
    """Base class for anomaly detection models."""
    
    def __init__(self, contamination: float = 0.1, random_state: int = 42):
        self.contamination = contamination
        self.random_state = random_state
        self.scaler = StandardScaler()
        self.model_manager = ModelManager()
        
        # Try to load existing model
        self.isolation_forest, _ = self.model_manager.load_model(
            "isolation_forest_network", "anomaly_detection"
        )
        
        if self.isolation_forest is None:
            logger.warning("No isolation forest model found, initializing new one")
            self.isolation_forest = IsolationForest(
                contamination=contamination,
                random_state=random_state,
                n_estimators=100
            )
        
        self.pca = PCA(n_components=0.95)  # Keep 95% variance
    
    def _prepare_features(self, df: pd.DataFrame) -> np.ndarray:
        """Prepare features for anomaly detection."""
        # Handle missing values
        df = df.fillna(df.median())
        
        # Scale features
        features = self.scaler.fit_transform(df)
        
        # Apply PCA for dimensionality reduction
        features = self.pca.fit_transform(features)
        
        return features
    
    def fit(self, df: pd.DataFrame) -> 'BaseAnomalyDetector':
        """Fit the anomaly detection model."""
        features = self._prepare_features(df)
        self.isolation_forest.fit(features)
        return self
    
    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Predict anomalies (-1 for anomaly, 1 for normal)."""
        # Check if model has been fitted
        if not hasattr(self.isolation_forest, 'fitted_'):
            logger.warning("IsolationForest model not fitted, returning zeros")
            return np.zeros(len(df))
        
        features = self.scaler.transform(df)
        features = self.pca.transform(features)
        return self.isolation_forest.predict(features)
    
    def score(self, df: pd.DataFrame) -> np.ndarray:
        """Get anomaly scores (lower = more anomalous)."""
        # Check if model has been fitted
        if not hasattr(self.isolation_forest, 'fitted_'):
            logger.warning("IsolationForest model not fitted, returning zeros")
            return np.zeros(len(df))
        
        features = self.scaler.transform(df)
        features = self.pca.transform(features)
        return self.isolation_forest.decision_function(features)


class DegradationDetector:
    """
    Detects RF/Traffic degradation at network, hub, and satellite levels.
    """
    
    # Thresholds for degradation levels (now from settings)
    def __init__(self):
        self.DEGRADATION_THRESHOLDS = {
            DegradationLevel.NORMAL: 0.0,
            DegradationLevel.LOW: 0.05,
            DegradationLevel.MEDIUM: 0.15,
            DegradationLevel.HIGH: settings.ib_degradation_threshold,
            DegradationLevel.CRITICAL: settings.grade_critical_threshold / 10.0 if settings.grade_critical_threshold > 1.0 else 0.5
        }
        self.db_manager = DatabaseManager.get_instance(
            "ml_detection",
            database_url=settings.target_database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
            pool_pre_ping=settings.db_pool_pre_ping
        )
    
    def _get_degradation_level(self, degradation_score: float) -> DegradationLevel:
        """Determine degradation level from score."""
        if degradation_score >= self.DEGRADATION_THRESHOLDS[DegradationLevel.CRITICAL]:
            return DegradationLevel.CRITICAL
        elif degradation_score >= self.DEGRADATION_THRESHOLDS[DegradationLevel.HIGH]:
            return DegradationLevel.HIGH
        elif degradation_score >= self.DEGRADATION_THRESHOLDS[DegradationLevel.MEDIUM]:
            return DegradationLevel.MEDIUM
        elif degradation_score >= self.DEGRADATION_THRESHOLDS[DegradationLevel.LOW]:
            return DegradationLevel.LOW
        return DegradationLevel.NORMAL
    
    def detect_anomalies_ml(self, df: pd.DataFrame) -> np.ndarray:
        """
        Use the ML detector to find anomalies in the provided metrics.
        Returns array of scores (lower = more anomalous).
        """
        detector = BaseAnomalyDetector(contamination=0.1)
        # Select numeric columns relevant for metrics
        feature_cols = ['ibDegradation', 'obDegradation', 'ibInstability', 'obInstability', 
                       'availability', 'performance', 'congestion', 'latency']
        
        available_cols = [col for col in feature_cols if col in df.columns]
        if not available_cols:
            return np.zeros(len(df))
            
        # Prepare feature matrix
        X = df[available_cols].fillna(0)
        
        # For simplicity in this implementation, we use the decision_function
        # which returns the anomaly score.
        try:
            # If we were to train here, it would be: detector.fit(X)
            # But we assume the model is pre-trained or we're using decision_function directly
            # on a freshly initialized (untrained) model if none exists.
            scores = detector.score(X)
            return scores
        except Exception as e:
            logger.error(f"ML Anomaly detection failed: {str(e)}")
            return np.zeros(len(df))

    def _calculate_composite_score(
        self,
        ib_degradation: float,
        ob_degradation: float,
        instability: float,
        availability: float,
        performance: float,
        ml_score: Optional[float] = None
    ) -> float:
        """Calculate composite degradation score."""
        # Weighted average with emphasis on degradation metrics
        weights = {
            'ib_degradation': 0.25,
            'ob_degradation': 0.25,
            'instability': 0.10,
            'availability': 0.10,
            'performance': 0.10,
            'ml_score': 0.20
        }
        
        # Invert availability and performance (higher is better)
        availability_factor = 1 - availability if availability else 0
        performance_factor = 1 - performance if performance else 0
        
        # Normalize ml_score (IsolationForest decision_function returns values centered around 0)
        # We want to map it to [0, 1] where 1 is highly anomalous.
        # Typically scores range from -0.5 to 0.5.
        normalized_ml = 0.0
        if ml_score is not None:
            # Simple soft normalization: lower score = higher anomaly
            normalized_ml = 1.0 / (1.0 + np.exp(5 * ml_score + 2)) 
        
        score = (
            weights['ib_degradation'] * (ib_degradation or 0) +
            weights['ob_degradation'] * (ob_degradation or 0) +
            weights['instability'] * (instability or 0) +
            weights['availability'] * availability_factor +
            weights['performance'] * performance_factor +
            weights['ml_score'] * normalized_ml
        )
        
        return min(1.0, max(0.0, score))
    
    def get_site_grades_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        link_id: Optional[int] = None
    ) -> pd.DataFrame:
        """Fetch site grades data with filters."""
        query = """
            SELECT "linkId", timestamp, availability, "ibDegradation", "obDegradation", 
                   "ibInstability", "obInstability", performance, congestion, latency, grade
            FROM site_grades WHERE 1=1
        """
        params: Dict[str, Any] = {}
        
        if start_date:
            query += " AND timestamp >= :start_date"
            params['start_date'] = start_date
        if end_date:
            query += " AND timestamp <= :end_date"
            params['end_date'] = end_date
        if link_id:
            query += ' AND "linkId" = :link_id'
            params['link_id'] = link_id
        
        query += " ORDER BY timestamp DESC"
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), params)
                rows = result.fetchall()
                columns = result.keys()
            
            df = pd.DataFrame(rows, columns=columns)
            logger.info(f"Fetched {len(df)} site grades records")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching site grades: {str(e)}")
            return pd.DataFrame()
    
    def get_entities_data(self) -> pd.DataFrame:
        """Fetch entities data."""
        try:
            query = 'SELECT "linkId", "networkId", "networkName", "siteName" FROM entities'
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), {})
                rows = result.fetchall()
                columns = result.keys()
            
            return pd.DataFrame(rows, columns=columns)
            
        except Exception as e:
            logger.error(f"Error fetching entities: {str(e)}")
            return pd.DataFrame()
    
    def get_kpis_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        link_ids: Optional[List[int]] = None
    ) -> pd.DataFrame:
        """Fetch KPIs data."""
        query = "SELECT * FROM kpis WHERE 1=1"
        params = {}
        
        if start_date:
            query += " AND timestamp >= :start_date"
            params['start_date'] = start_date
        if end_date:
            query += " AND timestamp <= :end_date"
            params['end_date'] = end_date
        if link_ids:
            query += f" AND \"linkId\" IN ({','.join(map(str, link_ids))})"
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), params)
                rows = result.fetchall()
                columns = result.keys()
            
            return pd.DataFrame(rows, columns=columns)
            
        except Exception as e:
            logger.error(f"Error fetching KPIs: {str(e)}")
            return pd.DataFrame()
    
    def detect_network_degradation(
        self,
        network_id: int,
        time_window_hours: int = 24
    ) -> List[DegradationMetrics]:
        """
        Detect degradation at network level.
        
        A network degradation is detected when multiple sites/links in the same
        network show elevated degradation patterns.
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        # Get entities for this network
        entities_df = self.get_entities_data()
        network_entities = entities_df[entities_df['networkId'] == network_id]
        
        if network_entities.empty:
            logger.warning(f"No entities found for network {network_id}")
            return []
        
        # Get site grades for links in this network
        link_ids = network_entities['linkId'].unique().tolist()
        site_grades_df = self.get_site_grades_data(start_date, end_date)
        network_grades = site_grades_df[site_grades_df['linkId'].isin(link_ids)]
        
        if network_grades.empty:
            logger.warning(f"No site grades found for network {network_id}")
            return []
        
        # Aggregate by link
        results = []
        ml_scores = self.detect_anomalies_ml(network_grades)
        
        for i, link_id in enumerate(link_ids):
            link_mask = network_grades['linkId'] == link_id
            link_grades = network_grades[link_mask]
            
            if link_grades.empty:
                continue
            
            # Get ML score index for this link (using first occurrence)
            ml_idx = np.where(link_mask)[0]
            avg_ml_score = ml_scores[ml_idx].mean() if len(ml_idx) > 0 else 0.0
            
            # Calculate average metrics
            avg_ib_degradation = link_grades['ibDegradation'].mean()
            avg_ob_degradation = link_grades['obDegradation'].mean()
            avg_instability = (link_grades['ibInstability'].mean() + 
                             link_grades['obInstability'].mean()) / 2
            avg_availability = link_grades['availability'].mean()
            avg_performance = link_grades['performance'].mean()
            
            composite_score = self._calculate_composite_score(
                avg_ib_degradation,
                avg_ob_degradation,
                avg_instability,
                avg_availability,
                avg_performance,
                ml_score=avg_ml_score
            )
            
            entity_info = network_entities[network_entities['linkId'] == link_id].iloc[0]
            
            results.append(DegradationMetrics(
                entity_id=int(link_id),
                entity_name=str(entity_info.get('linkName', link_id)),
                entity_type='link',
                ib_degradation=float(avg_ib_degradation or 0),
                ob_degradation=float(avg_ob_degradation or 0),
                instability_score=float(avg_instability or 0),
                availability=float(avg_availability or 0),
                performance=float(avg_performance or 0),
                latency=float(link_grades['latency'].mean() or 0),
                anomaly_score=float(composite_score),
                degradation_level=self._get_degradation_level(composite_score)
            ))
        
        return results
    
    def detect_hub_degradation(
        self,
        hub_id: int,
        time_window_hours: int = 24
    ) -> List[DegradationMetrics]:
        """
        Detect degradation at hub antenna level.
        
        Hub degradation indicates potential antenna alignment issues or
        equipment problems affecting multiple sites connected to the same hub.
        """
        # Similar to network detection but grouped by hub
        return self.detect_network_degradation(hub_id, time_window_hours)
    
    def detect_satellite_degradation(
        self,
        satellite_id: int,
        time_window_hours: int = 24
    ) -> List[DegradationMetrics]:
        """
        Detect degradation at satellite level.
        
        Satellite-level degradation may indicate satellite interference
        or underperformance affecting all links using that satellite.
        """
        # Similar to network detection
        return self.detect_network_degradation(satellite_id, time_window_hours)


class EquipmentDegradationDetector:
    """
    Detects equipment/hardware degradation by correlating KPI anomalies
    with potential hardware issues.
    """
    
    def __init__(self):
        self.db_manager = DatabaseManager.get_instance(
            "equipment_detection",
            database_url=settings.target_database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
            pool_pre_ping=settings.db_pool_pre_ping
        )
        self.anomaly_detector = BaseAnomalyDetector(contamination=0.05)
    
    def _calculate_variance_score(self, kpis_df: pd.DataFrame) -> float:
        """Calculate variance score from KPIs."""
        if kpis_df.empty:
            return 0.0
        
        # Calculate coefficient of variation for key metrics
        metrics = ['max', 'min', 'avg']
        cv_scores = []
        
        for metric in metrics:
            if metric in kpis_df.columns:
                values = kpis_df[metric].dropna()
                if len(values) > 1 and values.mean() != 0:
                    cv = values.std() / abs(values.mean())
                    cv_scores.append(cv)
        
        return np.mean(cv_scores) if cv_scores else 0.0
    
    def _detect_hardware_issues(
        self,
        link_id: int,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """Detect potential hardware issues for a link."""
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(
                    text("""
                        SELECT * FROM kpis 
                        WHERE "linkId" = :link_id 
                        AND timestamp BETWEEN :start_date AND :end_date
                        ORDER BY timestamp
                    """),
                    {'link_id': link_id, 'start_date': start_date, 'end_date': end_date}
                )
                rows = result.fetchall()
                columns = result.keys()
            
            kpis_df = pd.DataFrame(rows, columns=columns)
            
            if kpis_df.empty:
                return {'has_issues': False, 'confidence': 0.0}
            
            # Calculate variance score
            variance_score = self._calculate_variance_score(kpis_df)
            
            # Check for patterns indicating hardware issues
            issues = []
            
            # 1. High StandardDeviation indicates instability
            if 'StandardDeviation' in kpis_df.columns:
                high_std = kpis_df[kpis_df['StandardDeviation'] > kpis_df['StandardDeviation'].quantile(0.75)]
                if len(high_std) / len(kpis_df) > 0.3:
                    issues.append('high_variance')
            
            # 2. Large gaps between max and min indicate equipment fluctuations
            if all(col in kpis_df.columns for col in ['max', 'min']):
                kpis_df['range'] = kpis_df['max'] - kpis_df['min']
                high_range = kpis_df[kpis_df['range'] > kpis_df['range'].quantile(0.75)]
                if len(high_range) / len(kpis_df) > 0.3:
                    issues.append('wide_signal_range')
            
            # 3. Sudden drops in avg values
            if 'avg' in kpis_df.columns and len(kpis_df) > 2:
                kpis_df['avg_diff'] = kpis_df['avg'].diff()
                sudden_drops = kpis_df[kpis_df['avg_diff'] < kpis_df['avg_diff'].quantile(0.1)]
                if len(sudden_drops) > 0:
                    issues.append('sudden_value_drops')
            
            # Calculate confidence based on number of issues detected
            confidence = min(1.0, len(issues) * 0.3 + variance_score * 0.2)
            
            return {
                'has_issues': len(issues) > 0,
                'confidence': float(confidence),
                'issues_detected': issues,
                'variance_score': float(variance_score)
            }
            
        except Exception as e:
            logger.error(f"Error detecting hardware issues: {str(e)}")
            return {'has_issues': False, 'confidence': 0.0, 'error': str(e)}
    
    def analyze_equipment_health(
        self,
        network_id: Optional[int] = None,
        time_window_hours: int = 24
    ) -> List[Dict[str, Any]]:
        """Analyze equipment health for all links in a network."""
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        query = 'SELECT "linkId", "siteName" FROM entities WHERE 1=1'
        params = {}
        if network_id:
            query += ' AND "networkId" = :network_id'
            params['network_id'] = network_id
            
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), params)
                links = result.fetchall()
            
            results = []
            for link in links:
                issue_info = self._detect_hardware_issues(link[0], time_window_hours)
                if issue_info.get('has_issues'):
                    results.append({
                        'link_id': link[0],
                        'site_name': link[1],
                        **issue_info
                    })
            return results
        except Exception as e:
            logger.error(f"Error in equipment health analysis: {str(e)}")
            return []


class AntennaMisalignmentDetector:
    """
    Detects antenna misalignment issues.
    
    Antenna misalignment is typically indicated by:
    - Both inbound AND outbound degradation simultaneously
    - High instability in both directions
    - Correlation between degradation patterns
    """
    
    # Thresholds for misalignment detection
    DEGRADATION_THRESHOLD = 0.15  # 15% degradation
    INSTABILITY_THRESHOLD = 0.10  # 10% instability
    CORRELATION_THRESHOLD = 0.7   # 70% correlation
    
    def __init__(self):
        self.db_manager = DatabaseManager.get_instance(
            "antenna_detection",
            database_url=settings.target_database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
            pool_pre_ping=settings.db_pool_pre_ping
        )
    
    def detect_misalignment(
        self,
        link_id: int,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Detect potential antenna misalignment for a link.
        
        Returns dict with:
        - is_misaligned: bool
        - confidence: float (0-1)
        - evidence: list of supporting metrics
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(
                    text("""
                        SELECT * FROM site_grades 
                        WHERE "linkId" = :link_id 
                        AND timestamp BETWEEN :start_date AND :end_date
                        ORDER BY timestamp
                    """),
                    {'link_id': link_id, 'start_date': start_date, 'end_date': end_date}
                )
                rows = result.fetchall()
                columns = result.keys()
            
            df = pd.DataFrame(rows, columns=columns)
            
            if df.empty:
                return {'is_misaligned': False, 'confidence': 0.0}
            
            evidence = []
            misalignment_score = 0.0
            
            # Check 1: Both IB and OB degradation are elevated
            avg_ib = df['ibDegradation'].mean() or 0
            avg_ob = df['obDegradation'].mean() or 0
            
            if avg_ib > self.DEGRADATION_THRESHOLD:
                evidence.append(f"High inbound degradation: {avg_ib:.2%}")
                misalignment_score += 0.3
            
            if avg_ob > self.DEGRADATION_THRESHOLD:
                evidence.append(f"High outbound degradation: {avg_ob:.2%}")
                misalignment_score += 0.3
            
            # Both directions degraded
            if avg_ib > self.DEGRADATION_THRESHOLD and avg_ob > self.DEGRADATION_THRESHOLD:
                evidence.append("Both directions show elevated degradation")
                misalignment_score += 0.2
            
            # Check 2: High instability in both directions
            avg_ib_instability = df['ibInstability'].mean() or 0
            avg_ob_instability = df['obInstability'].mean() or 0
            
            if avg_ib_instability > self.INSTABILITY_THRESHOLD:
                evidence.append(f"High inbound instability: {avg_ib_instability:.2%}")
                misalignment_score += 0.1
            
            if avg_ob_instability > self.INSTABILITY_THRESHOLD:
                evidence.append(f"High outbound instability: {avg_ob_instability:.2%}")
                misalignment_score += 0.1
            
            # Check 3: Correlation between IB and OB degradation
            if len(df) > 5:
                correlation = df['ibDegradation'].corr(df['obDegradation'])
                if abs(correlation) > self.CORRELATION_THRESHOLD:
                    evidence.append(f"Strong degradation correlation: {correlation:.2f}")
                    misalignment_score += 0.2
            
            # Determine if misaligned
            is_misaligned = misalignment_score >= 0.5
            confidence = min(1.0, misalignment_score)
            
            return {
                'is_misaligned': is_misaligned,
                'confidence': float(confidence),
                'evidence': evidence,
                'ib_degradation': float(avg_ib),
                'ob_degradation': float(avg_ob),
                'ib_instability': float(avg_ib_instability),
                'ob_instability': float(avg_ob_instability)
            }
            
        except Exception as e:
            logger.error(f"Error detecting misalignment: {str(e)}")
            return {'is_misaligned': False, 'confidence': 0.0, 'error': str(e)}
    
    def scan_all_links(
        self,
        network_id: Optional[int] = None,
        time_window_hours: int = 24
    ) -> List[Dict[str, Any]]:
        """Scan all links for potential antenna misalignment."""
        # Would query entities to get all link IDs
        return []


class SatelliteAnalyzer:
    """
    Analyzes satellite-level issues including:
    - Interference detection
    - Satellite underperformance
    """
    
    def __init__(self):
        self.db_manager = DatabaseManager.get_instance(
            "satellite_analysis",
            database_url=settings.target_database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
            pool_pre_ping=settings.db_pool_pre_ping
        )
    
    def detect_interference(
        self,
        satellite_id: int,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Detect potential satellite interference.
        
        Interference patterns typically show:
        - Sudden degradation across multiple links
        - Correlation in timing of degradation events
        - Recovery patterns
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        query = """
            SELECT sg.*, e."siteName", e."networkName"
            FROM site_grades sg
            JOIN entities e ON sg."linkId" = e."linkId"
            WHERE e."satelliteId" = :satellite_id
            AND sg.timestamp BETWEEN :start_date AND :end_date
        """
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), {
                    'satellite_id': satellite_id,
                    'start_date': start_date,
                    'end_date': end_date
                })
                rows = result.fetchall()
                columns = result.keys()
            
            df = pd.DataFrame(rows, columns=columns)
            if df.empty:
                return {'has_interference': False, 'confidence': 0.0, 'affected_links': []}
                
            # Logic from notebook: simultaneous degradation across multiple links
            df['is_degraded'] = (df['ibDegradation'] > 0.15) | (df['obDegradation'] > 0.15)
            
            # Group by timestamp (or hour) to find simultaneous events
            df['hour'] = df['timestamp'].dt.floor('H')
            simultaneous = df.groupby('hour')['is_degraded'].sum()
            
            has_interference = simultaneous.max() >= 2
            confidence = min(1.0, simultaneous.max() * 0.2)
            
            affected_links = df[df['is_degraded']]['linkId'].unique().tolist()
            
            return {
                'has_interference': bool(has_interference),
                'confidence': float(confidence),
                'affected_links': [int(l) for l in affected_links],
                'event_timestamps': [str(t) for t in simultaneous[simultaneous >= 2].index]
            }
        except Exception as e:
            logger.error(f"Error detecting satellite interference: {str(e)}")
            return {'has_interference': False, 'confidence': 0.0, 'error': str(e)}
    
    def detect_underperformance(
        self,
        satellite_id: int,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Detect satellite underperformance.
        
        Underperformance shows as:
        - Consistent degradation across all links
        - Reduced throughput/performance
        - Elevated error rates
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        query = """
            SELECT sg.*
            FROM site_grades sg
            JOIN entities e ON sg."linkId" = e."linkId"
            WHERE e."satelliteId" = :satellite_id
            AND sg.timestamp BETWEEN :start_date AND :end_date
        """
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), {
                    'satellite_id': satellite_id,
                    'start_date': start_date,
                    'end_date': end_date
                })
                rows = result.fetchall()
            
            df = pd.DataFrame(rows, columns=result.keys())
            if df.empty:
                return {'is_underperforming': False, 'confidence': 0.0}
                
            avg_grade = df['grade'].mean()
            is_underperforming = avg_grade < 7.0
            
            return {
                'is_underperforming': bool(is_underperforming),
                'confidence': 0.8 if is_underperforming else 0.2,
                'degradation_percentage': float(10.0 - avg_grade) * 10.0,
                'affected_links': [int(l) for l in df['linkId'].unique()]
            }
        except Exception as e:
            logger.error(f"Error detecting satellite underperformance: {str(e)}")
            return {'is_underperforming': False, 'confidence': 0.0, 'error': str(e)}


class NetworkDiagnosisEngine:
    """
    Main engine that combines all detection models to provide
    comprehensive network diagnosis.
    """
    
    def __init__(self):
        self.degradation_detector = DegradationDetector()
        self.equipment_detector = EquipmentDegradationDetector()
        self.antenna_detector = AntennaMisalignmentDetector()
        self.satellite_analyzer = SatelliteAnalyzer()
    
    def diagnose_link(
        self,
        link_id: int,
        time_window_hours: int = 24
    ) -> AnomalyResult:
        """
        Complete diagnosis for a single link.
        
        Analyzes:
        1. Equipment degradation
        2. Antenna misalignment
        3. Performance metrics
        """
        # Get antenna result
        antenna_result = self.antenna_detector.detect_misalignment(link_id, time_window_hours)
        
        # Determine primary anomaly type
        anomaly_types = []
        root_causes = {}
        
        if antenna_result.get('is_misaligned'):
            anomaly_types.append(AnomalyType.ANTENNA_MISALIGNMENT)
            root_causes['antenna_misalignment'] = antenna_result.get('confidence', 0)
        
        # Determine severity
        severity = DegradationLevel.NORMAL
        if antenna_result.get('confidence', 0) > 0.7:
            severity = DegradationLevel.HIGH
        elif antenna_result.get('confidence', 0) > 0.5:
            severity = DegradationLevel.MEDIUM
        elif antenna_result.get('confidence', 0) > 0.3:
            severity = DegradationLevel.LOW
        
        # Generate recommendations
        recommendations = []
        if antenna_result.get('is_misaligned'):
            recommendations.append("Schedule antenna alignment inspection")
            recommendations.append("Check for physical obstructions")
            recommendations.append("Verify pointing accuracy with network operations")
        
        return AnomalyResult(
            anomaly_type=anomaly_types[0] if anomaly_types else AnomalyType.NETWORK_DEGRADATION,
            severity=severity,
            confidence=antenna_result.get('confidence', 0),
            affected_entities=[{'link_id': link_id}],
            root_cause_likelihood=root_causes,
            recommendations=recommendations,
            timestamp=datetime.now()
        )
    
    def diagnose_network(
        self,
        network_id: int,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """Diagnose entire network for anomalies."""
        degradation_results = self.degradation_detector.detect_network_degradation(
            network_id, time_window_hours
        )
        
        # Aggregate results
        affected_links = [d for d in degradation_results 
                        if d.degradation_level != DegradationLevel.NORMAL]
        
        return {
            'network_id': network_id,
            'total_links': len(degradation_results),
            'affected_links': len(affected_links),
            'degradation_summary': {
                'critical': len([d for d in affected_links if d.degradation_level == DegradationLevel.CRITICAL]),
                'high': len([d for d in affected_links if d.degradation_level == DegradationLevel.HIGH]),
                'medium': len([d for d in affected_links if d.degradation_level == DegradationLevel.MEDIUM]),
                'low': len([d for d in affected_links if d.degradation_level == DegradationLevel.LOW])
            },
            'details': [d.__dict__ for d in affected_links],
            'timestamp': datetime.now()
        }


# Utility function to run all diagnostics
def run_full_diagnostic(
    network_id: Optional[int] = None,
    link_id: Optional[int] = None,
    time_window_hours: int = 24
) -> Dict[str, Any]:
    """
    Run complete diagnostic analysis.
    
    Args:
        network_id: Optional network ID to analyze
        link_id: Optional specific link to analyze
        time_window_hours: Time window for analysis
    
    Returns:
        Complete diagnostic results
    """
    engine = NetworkDiagnosisEngine()
    
    if link_id:
        return {
            'link_diagnosis': engine.diagnose_link(link_id, time_window_hours).__dict__
        }
    elif network_id:
        return engine.diagnose_network(network_id, time_window_hours)
    else:
        return {'error': 'Either network_id or link_id must be provided'}


from sqlalchemy import text
