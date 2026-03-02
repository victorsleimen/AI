import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from app.services.operational_analytics import OperationalAnalyticsService
from app.services.correlation_service import RFDegradationCorrelator

def test_operational_analytics():
    print("Testing OperationalAnalyticsService...")
    service = OperationalAnalyticsService()
    
    # Mock network ID (assume 1 exists or will just return no data)
    network_id = 1
    
    traffic = service.analyze_traffic_trends(network_id)
    print(f"Traffic Trends: {traffic}")
    
    capacity = service.predict_capacity_needs(network_id)
    print(f"Capacity Prediction: {capacity}")
    
    temp = service.detect_temperature_spikes(network_id)
    print(f"Temperature Spikes: {temp}")

def test_interference_detection():
    print("\nTesting RFDegradationCorrelator Interference Detection...")
    correlator = RFDegradationCorrelator()
    link_id = 1
    
    interference = correlator.detect_rsl_interference(link_id)
    print(f"Interference Result: {interference}")

if __name__ == "__main__":
    try:
        test_operational_analytics()
        test_interference_detection()
    except Exception as e:
        print(f"Error: {e}")
