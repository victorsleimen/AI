"""
Recommendation Model Service

This module implements the recommendation model from the Jupyter notebook:
- Uses GradientBoostingClassifier to predict links needing recommendations
- Based on grade, availability, performance, congestion, latency, degradation metrics

Author: BCAI Data Science Team
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Any, Optional
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

from sqlalchemy import text
from loguru import logger

from app.core.database import DatabaseManager
from app.core.config import settings
from app.services.model_management import ModelManager


class RecommendationPriority(str, Enum):
    """Priority levels for recommendations."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class LinkRecommendation:
    """Recommendation for a specific link."""
    link_id: int
    link_name: str
    network_id: int
    network_name: str
    current_grade: float
    needs_recommendation: bool
    confidence: float
    priority: RecommendationPriority
    reasons: List[str]
    recommended_actions: List[str]


class RecommendationEngine:
    """
    Recommendation engine for identifying links needing performance optimization.
    
    Based on the gradient boosting model from the notebook:
    - Analyzes grade, availability, performance, congestion, latency
    - Identifies links that would benefit from optimization
    - Provides actionable recommendations
    """
    
    def __init__(self):
        # Thresholds from settings
        self.GRADE_THRESHOLD = settings.grade_warning_threshold
        self.CRITICAL_GRADE = settings.grade_critical_threshold
        
        self.db_manager = DatabaseManager.get_instance(
            "recommendation_engine",
            database_url=settings.target_database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
            pool_pre_ping=settings.db_pool_pre_ping
        )
        
        self.model_manager = ModelManager()
        self.model, _ = self.model_manager.load_model(
            "gb_recommendation", "recommendations"
        )
        self.scaler, _ = self.model_manager.load_model(
            "recommendation_scaler", "recommendations"
        )
        
        if self.model is None:
            logger.warning("Recommendation model not found, using rule-based approach")
    
    def _get_priority(self, grade: float, confidence: float) -> RecommendationPriority:
        """Determine priority based on grade and confidence."""
        if grade < self.CRITICAL_GRADE:
            return RecommendationPriority.CRITICAL
        elif grade < self.GRADE_THRESHOLD:
            if confidence > 0.7:
                return RecommendationPriority.HIGH
            return RecommendationPriority.MEDIUM
        return RecommendationPriority.LOW
    
    def get_recommendation_data(
        self,
        network_id: Optional[int] = None,
        customer_id: Optional[int] = None,
        limit: int = 1000
    ) -> pd.DataFrame:
        """
        Fetch data for recommendation analysis.
        
        Corresponds to data loading in the notebook.
        """
        query = """
            SELECT 
                sg."linkId" as link_id,
                sg.timestamp,
                sg.availability,
                sg.performance,
                sg.congestion,
                sg.latency,
                sg."ibDegradation" as ib_degradation,
                sg."obDegradation" as ob_degradation,
                sg."ibInstability" as ib_instability,
                sg."obInstability" as ob_instability,
                sg."upTime" as up_time,
                sg.grade,
                e."networkId" as network_id,
                e."networkName" as network_name,
                e."siteName" as site_name
            FROM site_grades sg
            LEFT JOIN entities e ON sg."linkId" = e."linkId"
            WHERE 1=1
        """
        params = {}
        
        if network_id:
            query += " AND e.\"networkId\" = :network_id"
            params['network_id'] = network_id
        
        if customer_id:
            query += " AND e.\"customerId\" = :customer_id"
            params['customer_id'] = customer_id
        
        query += " ORDER BY sg.timestamp DESC LIMIT :limit"
        params['limit'] = limit
        
        try:
            with self.db_manager.get_session() as session:
                result = session.execute(text(query), params)
                rows = result.fetchall()
                columns = result.keys()
            
            df = pd.DataFrame(rows, columns=columns)
            logger.info(f"Fetched {len(df)} records for recommendations")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching recommendation data: {str(e)}")
            return pd.DataFrame()
    
    def generate_recommendations(
        self,
        network_id: Optional[int] = None,
        customer_id: Optional[int] = None,
        min_priority: RecommendationPriority = RecommendationPriority.LOW
    ) -> List[LinkRecommendation]:
        """
        Generate recommendations for links needing optimization.
        
        Uses ML model for prediction with rule-based fallback:
        - Model predicts probability of needing recommendation
        - Grade < 7.0 fallback
        """
        df = self.get_recommendation_data(network_id, customer_id)
        
        if df.empty:
            logger.warning("No data available for recommendations")
            return []
        
        # Aggregate by link (get latest values)
        latest_data = df.groupby('link_id').first().reset_index()
        
        # Prepare features for ML model if available
        feature_cols = [
            'grade', 'availability', 'performance', 'congestion', 
            'latency', 'ib_degradation', 'ob_degradation'
        ]
        
        recommendations = []
        
        for _, row in latest_data.iterrows():
            grade = row.get('grade', 10.0)
            
            # ML prediction
            needs_recommendation = False
            confidence = 0.5
            
            if self.model and self.scaler:
                try:
                    # Prepare input vector
                    X = row[feature_cols].fillna(0).values.reshape(1, -1)
                    X_scaled = self.scaler.transform(X)
                    
                    # Predict probability of needing recommendation
                    prob = self.model.predict_proba(X_scaled)[0][1]
                    needs_recommendation = prob > 0.5
                    confidence = float(prob) if needs_recommendation else float(1.0 - prob)
                except Exception as e:
                    logger.error(f"ML Prediction failed for link {row['link_id']}: {str(e)}")
                    # Fallback to rules
                    needs_recommendation = grade < self.GRADE_THRESHOLD
                    confidence = 0.6
            else:
                # Rule-based fallback (model not available)
                needs_recommendation = grade < self.GRADE_THRESHOLD
                confidence = 0.8 if needs_recommendation else 0.5
            
            # Skip if doesn't need recommendation or grade is already good
            if not needs_recommendation and grade >= self.GRADE_THRESHOLD:
                continue
            
            # Determine priority
            priority = self._get_priority(grade, confidence)
            
            # Skip if below minimum priority
            priority_order = [RecommendationPriority.LOW, RecommendationPriority.MEDIUM, 
                            RecommendationPriority.HIGH, RecommendationPriority.CRITICAL]
            if priority_order.index(priority) < priority_order.index(min_priority):
                continue
            
            # Generate reasons
            reasons = []
            if grade < self.CRITICAL_GRADE:
                reasons.append(f"Critical grade: {grade:.1f}")
            elif grade < self.GRADE_THRESHOLD:
                reasons.append(f"Below threshold grade: {grade:.1f}")
            
            if needs_recommendation and not (grade < self.GRADE_THRESHOLD):
                reasons.append(f"ML model identified optimization potential (confidence: {confidence:.0%})")
            
            if row.get('availability', 1.0) < settings.availability_threshold:
                reasons.append(f"Low availability: {row['availability']:.1%}")
            
            if row.get('performance', 1.0) < settings.performance_threshold:
                reasons.append(f"Low performance: {row['performance']:.1%}")
            
            if row.get('congestion', 0) > settings.congestion_threshold:
                reasons.append(f"High congestion: {row['congestion']:.1%}")
            
            if row.get('ib_degradation', 0) > settings.ib_degradation_threshold:
                reasons.append(f"Inbound degradation: {row['ib_degradation']:.1%}")
            
            if row.get('ob_degradation', 0) > settings.ob_degradation_threshold:
                reasons.append(f"Outbound degradation: {row['ob_degradation']:.1%}")
            
            # Generate recommended actions based on issues
            actions = self._generate_actions(row)
            
            recommendations.append(LinkRecommendation(
                link_id=int(row['link_id']),
                link_name=str(row.get('site_name', row['link_id'])),
                network_id=int(row.get('network_id', 0)),
                network_name=str(row.get('network_name', 'Unknown')),
                current_grade=float(grade),
                needs_recommendation=True,
                confidence=confidence,
                priority=priority,
                reasons=reasons,
                recommended_actions=actions
            ))
        
        # Sort by priority
        priority_order = [RecommendationPriority.CRITICAL, RecommendationPriority.HIGH, 
                         RecommendationPriority.MEDIUM, RecommendationPriority.LOW]
        recommendations.sort(key=lambda x: priority_order.index(x.priority))
        
        return recommendations
    
    def _generate_actions(self, row: pd.Series) -> List[str]:
        """Generate recommended actions based on the issues detected."""
        actions = []
        
        # Grade-based actions
        grade = row.get('grade', 10.0)
        if grade < self.CRITICAL_GRADE:
            actions.append("URGENT: Schedule immediate site inspection")
            actions.append("Review all RF parameters and equipment status")
        elif grade < self.GRADE_THRESHOLD:
            actions.append("Schedule routine maintenance visit")
        
        # Availability actions
        availability = row.get('availability', 1.0)
        if availability < settings.availability_threshold:
            actions.append("Investigate uptime issues and connectivity problems")
        
        # Performance actions
        performance = row.get('performance', 1.0)
        if performance < settings.performance_threshold:
            actions.append("Analyze throughput and bandwidth utilization")
            actions.append("Consider bandwidth upgrade if consistently high demand")
        
        # Congestion actions
        congestion = row.get('congestion', 0)
        if congestion > settings.congestion_threshold:
            actions.append("Review traffic patterns and consider QoS implementation")
            actions.append("Evaluate network capacity planning")
        
        # Degradation actions
        ib_deg = row.get('ib_degradation', 0)
        ob_deg = row.get('ob_degradation', 0)
        if ib_deg > settings.ib_degradation_threshold or ob_deg > settings.ob_degradation_threshold:
            actions.append("Check for antenna misalignment")
            actions.append("Verify RF signal quality and equipment health")
        
        # Instability actions
        ib_inst = row.get('ib_instability', 0)
        ob_inst = row.get('ob_instability', 0)
        if ib_inst > settings.instability_threshold or ob_inst > settings.instability_threshold:
            actions.append("Investigate signal instability sources")
            actions.append("Check for interference or environmental factors")
        
        # Latency actions
        latency = row.get('latency', 0)
        if latency > settings.latency_threshold:
            actions.append("Review latency-critical applications")
            actions.append("Consider network optimization or different route")
        
        if not actions:
            actions.append("Continue monitoring")
        
        return actions
    
    def get_improvement_plan(
        self,
        customer_id: int,
        network_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Get comprehensive improvement plan for a customer.
        
        Corresponds to the notebook's improvement plan endpoint.
        """
        recommendations = self.generate_recommendations(
            network_id=network_id,
            customer_id=customer_id
        )
        
        # Group by priority
        by_priority = {
            'critical': [],
            'high': [],
            'medium': [],
            'low': []
        }
        
        for rec in recommendations:
            by_priority[rec.priority.value].append({
                'link_id': rec.link_id,
                'link_name': rec.link_name,
                'network_name': rec.network_name,
                'current_grade': rec.current_grade,
                'reasons': rec.reasons,
                'recommended_actions': rec.recommended_actions
            })
        
        # Calculate improvement potential
        total_links = len(recommendations)
        critical_count = len(by_priority['critical'])
        high_count = len(by_priority['high'])
        
        # Estimate improvement
        estimated_improvement = 0
        if critical_count > 0:
            estimated_improvement += critical_count * 0.4  # 40% improvement for critical
        if high_count > 0:
            estimated_improvement += high_count * 0.25  # 25% improvement for high
        
        return {
            'customer_id': customer_id,
            'network_id': network_id,
            'total_links_analyzed': total_links,
            'links_requiring_action': total_links,
            'by_priority': by_priority,
            'estimated_improvement_percentage': estimated_improvement,
            'summary': {
                'critical': critical_count,
                'high': high_count,
                'medium': len(by_priority['medium']),
                'low': len(by_priority['low'])
            },
            'timestamp': datetime.now()
        }


def get_link_recommendations(
    link_id: int
) -> Dict[str, Any]:
    """Get recommendations for a specific link."""
    engine = RecommendationEngine()
    
    # Get data for this specific link
    df = engine.get_recommendation_data(limit=1)
    link_data = df[df['link_id'] == link_id]
    
    if link_data.empty:
        return {
            'link_id': link_id,
            'needs_recommendation': False,
            'message': 'No data available for this link'
        }
    
    row = link_data.iloc[0]
    grade = row.get('grade', 10.0)
    
    needs_rec = grade < engine.GRADE_THRESHOLD
    
    return {
        'link_id': link_id,
        'needs_recommendation': needs_rec,
        'current_grade': float(grade) if pd.notna(grade) else None,
        'priority': engine._get_priority(grade if pd.notna(grade) else 10.0, 0.8).value if needs_rec else 'none',
        'metrics': {
            'availability': float(row.get('availability', 0)) if pd.notna(row.get('availability')) else None,
            'performance': float(row.get('performance', 0)) if pd.notna(row.get('performance')) else None,
            'congestion': float(row.get('congestion', 0)) if pd.notna(row.get('congestion')) else None,
            'ib_degradation': float(row.get('ib_degradation', 0)) if pd.notna(row.get('ib_degradation')) else None,
            'ob_degradation': float(row.get('ob_degradation', 0)) if pd.notna(row.get('ob_degradation')) else None
        },
        'timestamp': datetime.now()
    }
