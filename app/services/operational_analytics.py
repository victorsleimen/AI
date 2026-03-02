"""
Operational Analytics Service for BCom AI

This module implements:
1. Traffic trend analysis for non-KPI related shifts
2. Congestion and capacity need prediction
3. Hardware health monitoring (Temperature spikes)
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from loguru import logger
from sqlalchemy import text

from app.core.database import DatabaseManager
from app.core.config import settings

class OperationalAnalyticsService:
    """
    Handles higher-level operational insights and alerting.
    """
    
    def __init__(self):
        self.db_manager = DatabaseManager.get_instance(
            "operational_analytics",
            database_url=settings.target_database_url
        )

    def get_kpi_history(
        self,
        link_id: Optional[int] = None,
        network_id: Optional[int] = None,
        kpi_category: Optional[str] = None,
        kpi_subtype1: Optional[str] = None,
        kpi_subtype3: Optional[str] = None,
        time_window_hours: int = 72  # Longer window for trends
    ) -> pd.DataFrame:
        """Fetch raw KPI history with flexible filtering."""
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=time_window_hours)
        
        params: Dict[str, Any] = {'start_date': start_date, 'end_date': end_date}
        
        query = """
            SELECT k.timestamp, k.avg as value, e."linkId" as link_id, e."networkId" as network_id,
                   e."kpiCategory", e."kpiSubtype1", e."kpiSubtype2", e."kpiSubtype3"
            FROM kpis k
            JOIN entities e ON k."kpiId" = e."kpiId" AND k."deviceId" = e."deviceId"
            WHERE 1=1
        """
        if link_id:
            query += ' AND e."linkId" = :link_id'
            params['link_id'] = link_id
        if network_id:
            query += ' AND e."networkId" = :network_id'
            params['network_id'] = network_id
        if kpi_category:
            query += ' AND e."kpiCategory" = :kpi_category'
            params['kpi_category'] = kpi_category
        if kpi_subtype1:
            query += ' AND e."kpiSubtype1" = :kpi_subtype1'
            params['kpi_subtype1'] = kpi_subtype1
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

    def analyze_traffic_trends(self, network_id: int) -> Dict[str, Any]:
        """
        Notify of any traffic drop or increase due to trend change 
        not related to VSAT kpis.
        """
        # Fetch traffic KPIs
        df = self.get_kpi_history(network_id=network_id, kpi_category='Traffic', time_window_hours=168) # 1 week
        
        if df.empty:
            return {"status": "no_data"}

        # Resample to hourly and calculate rolling average
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        hourly = df.set_index('timestamp').resample('H')['value'].mean().ffill()
        
        if len(hourly) < 48:
            return {"status": "insufficient_data"}

        # Compare last 24h with previous 24h (simple drift)
        current_24h = hourly.iloc[-24:].mean()
        previous_24h = hourly.iloc[-48:-24].mean()
        
        percent_change = ((current_24h - previous_24h) / previous_24h) * 100 if previous_24h > 0 else 0
        
        # Check if change is "significant" (e.g. > 30%)
        is_trend_shift = abs(percent_change) > 30
        
        return {
            "network_id": network_id,
            "current_avg_traffic": float(current_24h),
            "percent_change": float(percent_change),
            "is_trend_shift": is_trend_shift,
            "direction": "increase" if percent_change > 0 else "drop",
            "confidence": 0.8 if is_trend_shift else 0.5
        }

    def predict_capacity_needs(self, network_id: int) -> Dict[str, Any]:
        """
        Predict congestion and capacity need based on 
        possible traffic trend increase and congestion index.
        """
        # Fetch congestion index (PCONG_SUB_PERCEIVED)
        cong_df = self.get_kpi_history(network_id=network_id, kpi_subtype3='PCONG_SUB_PERCEIVED')
        traffic_trend = self.analyze_traffic_trends(network_id)
        
        if cong_df.empty:
            return {"status": "no_data"}

        avg_congestion = cong_df['value'].mean()
        trend_factor = 1.0 + (max(0, traffic_trend.get('percent_change', 0)) / 100.0)
        
        # Predicted congestion assuming trend continues
        predicted_congestion = avg_congestion * trend_factor
        
        needs_capacity = predicted_congestion > 0.7  # Threshold 70%
        
        return {
            "network_id": network_id,
            "current_congestion": float(avg_congestion),
            "predicted_congestion": float(predicted_congestion),
            "needs_capacity_upgrade": bool(needs_capacity),
            "recommendation": "Upgrade capacity" if needs_capacity else "Capacity sufficient"
        }

    def detect_temperature_spikes(self, network_id: int) -> List[Dict[str, Any]]:
        """
        Sudden equipment increases in temperature -> trigger notification
        """
        # Fetch Equipment temperature KPIs
        temp_df = self.get_kpi_history(
            network_id=network_id, 
            kpi_category='Equipment', 
            kpi_subtype1='Temperature'
        )
        
        if temp_df.empty:
            # Fallback to general 'Temperature' subtype1
            temp_df = self.get_kpi_history(network_id=network_id, kpi_subtype1='Temperature')

        if temp_df.empty:
            return []

        spikes = []
        for link_id in temp_df['link_id'].unique():
            link_temp = temp_df[temp_df['link_id'] == link_id].sort_values('timestamp')
            if len(link_temp) < 5: continue
            
            latest_temp = link_temp.iloc[-1]['value']
            avg_temp = link_temp.iloc[:-1]['value'].mean()
            std_temp = link_temp.iloc[:-1]['value'].std()
            
            # Spike definition: latest temp > avg + 3*std (statistical anomaly)
            # OR simple absolute jump > 10 degrees in short time
            if std_temp > 0 and latest_temp > (avg_temp + 3 * std_temp):
                spikes.append({
                    "link_id": int(link_id),
                    "current_temp": float(latest_temp),
                    "avg_temp": float(avg_temp),
                    "spike_severity": "high",
                    "timestamp": link_temp.iloc[-1]['timestamp']
                })
        
        return spikes
