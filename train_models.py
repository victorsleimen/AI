"""
Unified Training Script for BCAI AI Models

This script pulls data from the production database and trains/updates:
1. Isolation Forest (Anomaly Detection)
2. Gradient Boosting Classifier (Recommendation Engine)
3. StandardScaler (Feature Scaling)

Usage: python train_models.py
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from sklearn.ensemble import IsolationForest, GradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from loguru import logger

from app.core.config import settings
from app.services.model_management import ModelManager, ModelMetadata
from app.services.anomaly_detection import DegradationDetector
from app.services.recommendation_service import RecommendationEngine

def train_anomaly_model(df, model_manager):
    logger.info("Training Anomaly Detection Model (IsolationForest)...")
    
    feature_cols = [
        'ibDegradation', 'obDegradation', 'ibInstability', 'obInstability', 
        'availability', 'performance', 'congestion', 'latency'
    ]
    X = df[feature_cols].fillna(0)
    
    model = IsolationForest(contamination=0.1, random_state=42)
    model.fit(X)
    
    metadata = ModelMetadata(
        model_name="isolation_forest_network",
        version="1.0.0",
        model_type="IsolationForest",
        training_date=datetime.now().isoformat(),
        description="Core anomaly detection model for network degradation.",
        metrics={"n_samples": len(df)}
    )
    
    model_manager.save_model(model, "isolation_forest_network", "anomaly_detection", "v1", metadata)
    logger.success("Anomaly detection model saved.")

def train_recommendation_model(df, model_manager):
    logger.info("Training Recommendation Engine Model (GradientBoosting)...")
    
    feature_cols = [
        'grade', 'availability', 'performance', 'congestion', 
        'latency', 'ibDegradation', 'obDegradation'
    ]
    
    # Simple synthetic label for demonstration: sites with grade < 7.0 need recommendation
    # In a real scenario, this would be based on historical "Optimization Success" data
    X = df[feature_cols].fillna(0)
    y = (df['grade'] < settings.grade_warning_threshold).astype(int)
    
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    
    model = GradientBoostingClassifier(n_estimators=100, learning_rate=0.1, random_state=42)
    model.fit(X_scaled, y)
    
    # Save Scaler
    scaler_meta = ModelMetadata(
        model_name="recommendation_scaler",
        version="1.0.0",
        model_type="StandardScaler",
        training_date=datetime.now().isoformat(),
        description="Scaler for recommendation engine features."
    )
    model_manager.save_model(scaler, "recommendation_scaler", "recommendations", "v1", scaler_meta)
    
    # Save Model
    model_meta = ModelMetadata(
        model_name="gb_recommendation",
        version="1.0.0",
        model_type="GradientBoostingClassifier",
        training_date=datetime.now().isoformat(),
        description="Model to predict which links need optimization recommendations.",
        metrics={"accuracy_proxy": float(model.score(X_scaled, y))}
    )
    model_manager.save_model(model, "gb_recommendation", "recommendations", "v1", model_meta)
    
    logger.success("Recommendation models (GB + Scaler) saved.")

def main():
    logger.info("Starting model training process...")
    model_manager = ModelManager()
    
    # 1. Fetch Data
    # We use the existing logic in AnomalyDetector to get recent site grades
    detector = DegradationDetector()
    df = detector.get_site_grades_data(
        start_date=datetime.now() - timedelta(days=30) # Train on last 30 days
    )
    
    if df.empty:
        logger.error("No data found in 'site_grades' table. Please run the pipelines first.")
        return
    
    logger.info(f"Retrieved {len(df)} samples for training.")
    
    # 2. Train Models
    train_anomaly_model(df, model_manager)
    train_recommendation_model(df, model_manager)
    
    logger.info("All models trained successfully!")

if __name__ == "__main__":
    main()
