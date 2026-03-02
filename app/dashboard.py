import streamlit as st
import pandas as pd
import requests
from datetime import datetime
import time

# Page Configuration
st.set_page_config(
    page_title="BCom AI Operational Analytics",
    page_icon="📡",
    layout="wide"
)

# Custom CSS for Premium Look
st.markdown("""
<style>
    .main {
        background-color: #0e1117;
    }
    .stMetric {
        background-color: #161b22;
        padding: 15px;
        border-radius: 10px;
        border: 1px solid #30363d;
    }
    .status-card {
        padding: 20px;
        border-radius: 10px;
        margin-bottom: 20px;
    }
</style>
""", unsafe_allow_html=True)

# API Configuration
API_BASE_URL = "http://localhost:8011/api/v1/anomaly"

def fetch_data(endpoint, params=None):
    try:
        response = requests.get(f"{API_BASE_URL}{endpoint}", params=params, timeout=30)
        if response.status_code == 200:
            return response.json()
        elif response.status_code == 404:
            st.warning(f"Endpoint not found: {endpoint}")
        elif response.status_code >= 500:
            st.error(f"Server error: {response.status_code}")
        else:
            st.warning(f"Request returned status: {response.status_code}")
        return None
    except requests.exceptions.ConnectionError:
        st.error("❌ Cannot connect to API. Is the server running?")
        return None
    except requests.exceptions.Timeout:
        st.error("⏱️ Request timed out. Please try again.")
        return None
    except Exception as e:
        st.error(f"Error fetching data: {str(e)}")
        return None

def post_data(endpoint, body=None):
    try:
        response = requests.post(f"{API_BASE_URL}{endpoint}", json=body, timeout=60)
        if response.status_code == 200:
            return response.json()
        elif response.status_code == 404:
            st.warning(f"Endpoint not found: {endpoint}")
        else:
            st.warning(f"Request returned status: {response.status_code}")
        return None
    except requests.exceptions.ConnectionError:
        st.error("❌ Cannot connect to API. Is the server running?")
        return None
    except requests.exceptions.Timeout:
        st.error("⏱️ Request timed out. Please try again.")
        return None
    except Exception as e:
        st.error(f"Error posting data: {str(e)}")
        return None

# Sidebar
st.sidebar.title("BCom AI Control")
network_id = st.sidebar.number_input("Network ID", value=1, min_value=1)
link_id = st.sidebar.number_input("Link ID", value=1, min_value=1)
time_window = st.sidebar.slider("Analysis Window (Hours)", 1, 168, 24)

# Header
st.title("📡 Operational Analytics Dashboard")
st.markdown("---")

# Main Layout
tab1, tab2, tab3, tab4 = st.tabs([
    "🎯 Interference Analysis", 
    "📈 Traffic Trends", 
    "🔮 Capacity Prediction", 
    "🌡️ Equipment Health"
])

# --- TAB 1: Interference Analysis ---
with tab1:
    st.header("RF Interference Detection")
    if st.button("Run Detailed Interference Scan"):
        with st.spinner("Analyzing correlation patterns..."):
            try:
                result = post_data(f"/analytics/interference/{link_id}", body={"time_window_hours": time_window})
                if result and result.get("results"):
                    data = result["results"]
                    st.subheader(f"Results for Link {link_id}")
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        is_interfered = data.get("has_interference", False)
                        status_color = "🔴" if is_interfered else "🟢"
                        st.metric("Interference Detected", f"{status_color} {'YES' if is_interfered else 'NO'}")
                    with col2:
                        st.metric("Confidence Level", f"{data.get('confidence', 0)*100:.1f}%")
                    
                    if data.get("evidence"):
                        st.info("### Evidence Log")
                        for e in data["evidence"]:
                            st.write(f"- {e}")
                    
                    if data.get("error"):
                        st.error(f"Analysis error: {data['error']}")
                elif result is None:
                    st.warning("Could not complete interference analysis. Check API connectivity.")
                else:
                    st.warning("No interference data found for the selected criteria.")
            except Exception as e:
                st.error(f"Error running interference scan: {str(e)}")

# --- TAB 2: Traffic Trends ---
with tab2:
    st.header("Network Traffic Shifts")
    if st.button("Analyze Current Trends"):
        try:
            result = fetch_data(f"/analytics/traffic-trends/{network_id}")
            if result and result.get("results"):
                data = result["results"]
                
                # Display the actual fields returned by the API
                is_trend = data.get("is_trend_shift", False)
                percent_change = data.get("percent_change", 0)
                direction = data.get("direction", "unknown")
                current_traffic = data.get("current_avg_traffic", 0)
                confidence = data.get("confidence", 0)
                
                col1, col2 = st.columns(2)
                with col1:
                    status_icon = "⚠️" if is_trend else "✅"
                    st.metric("Significant Trend Shift", f"{status_icon} {'YES' if is_trend else 'NO'}")
                with col2:
                    st.metric("Percent Change", f"{percent_change:.1f}%")
                
                col3, col4 = st.columns(2)
                with col3:
                    st.metric("Current Traffic (avg)", f"{current_traffic:.2f}")
                with col4:
                    st.metric("Direction", direction.title())
                
                if is_trend:
                    st.warning(f"⚠️ Detected significant traffic {direction} of {abs(percent_change):.1f}% (confidence: {confidence:.0%})")
                else:
                    st.info("No significant traffic shifts detected in the analyzed period.")
            elif result is None:
                st.warning("Could not fetch traffic data. Check API connectivity.")
            else:
                st.info("No traffic trend data available for the selected network.")
        except Exception as e:
            st.error(f"Error analyzing traffic trends: {str(e)}")

# --- TAB 3: Capacity Prediction ---
with tab3:
    st.header("Future Capacity Forecasting")
    if st.button("Predict Capacity Needs"):
        try:
            result = fetch_data(f"/analytics/capacity-prediction/{network_id}")
            if result and result.get("results"):
                data = result["results"]
                pred = data.get("prediction_summary", {})
                
                col1, col2 = st.columns(2)
                with col1:
                    st.metric("Predicted Congestion Index", f"{pred.get('predicted_congestion', 0):.2f}")
                with col2:
                    growth = pred.get('traffic_growth_rate', 0)
                    st.metric("Expected Growth Rate", f"{growth*100:.1f}%")
                
                if pred.get("needs_expansion"):
                    st.error("⚠️ CAPACITY EXPANSION RECOMMENDED")
                    st.write(f"Recommendation: {pred.get('recommendation')}")
                else:
                    st.success("Capacity is sufficient for predicted demand.")
            elif result is None:
                st.warning("Could not generate prediction. Check API connectivity.")
            else:
                st.warning("Could not generate prediction. Ensure network data is available.")
        except Exception as e:
            st.error(f"Error predicting capacity: {str(e)}")

# --- TAB 4: Equipment Health ---
with tab4:
    st.header("Hardware Temperature Monitoring")
    if st.button("Check Temperature Spikes"):
        try:
            result = fetch_data(f"/analytics/equipment-temperature/{network_id}")
            if result and result.get("results"):
                data = result["results"]
                spikes = data.get("temperature_spikes", [])
                st.metric("Active Alerts", len(spikes))
                
                if spikes:
                    for spike in spikes:
                        with st.expander(f"Alert: {spike['device_id']}"):
                            st.write(f"**Current Temp:** {spike['current_temp']:.1f}°C")
                            st.write(f"**Anomaly Level:** {spike['z_score']:.1f}σ")
                else:
                    st.success("All equipment temperatures are within normal operating ranges.")
            elif result is None:
                st.warning("Could not check equipment health. Check API connectivity.")
            else:
                st.info("No temperature data available for the selected network.")
        except Exception as e:
            st.error(f"Error checking temperature: {str(e)}")

# Footer
st.sidebar.markdown("---")
st.sidebar.caption("BCom AI Version 2.0.1")
st.sidebar.write(f"Last checked: {datetime.now().strftime('%H:%M:%S')}")
