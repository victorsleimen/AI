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


# ============== Entity Lookup Functions ==============

@st.cache_data(ttl=300)
def get_customers():
    """Fetch all customers from the database."""
    result = fetch_data("/entities/customers")
    if result and result.get("customers"):
        return result["customers"]
    return []

@st.cache_data(ttl=300)
def get_networks(customer_id):
    """Fetch networks for a specific customer."""
    if not customer_id:
        return []
    result = fetch_data(f"/entities/networks?customer_id={customer_id}")
    if result and result.get("networks"):
        return result["networks"]
    return []

@st.cache_data(ttl=300)
def get_sites(customer_id, network_id):
    """Fetch sites for a specific customer and network."""
    if not customer_id or not network_id:
        return []
    result = fetch_data(f"/entities/sites?customer_id={customer_id}&network_id={network_id}")
    if result and result.get("sites"):
        return result["sites"]
    return []

@st.cache_data(ttl=300)
def get_links(customer_id):
    """Fetch links for a specific customer."""
    if not customer_id:
        return []
    result = fetch_data(f"/entities/links?customer_id={customer_id}")
    if result and result.get("links"):
        return result["links"]
    return []


# ============== Initialize Session State ==============

# Initialize session state for cascading selections
if 'customer_selected' not in st.session_state:
    st.session_state.customer_selected = False
if 'network_selected' not in st.session_state:
    st.session_state.network_selected = False
if 'site_selected' not in st.session_state:
    st.session_state.site_selected = False
if 'link_selected' not in st.session_state:
    st.session_state.link_selected = False

# Track previous selections to detect changes
if 'prev_customer' not in st.session_state:
    st.session_state.prev_customer = None
if 'prev_network' not in st.session_state:
    st.session_state.prev_network = None


# ============== Sidebar with Cascading Lookups ==============

st.sidebar.title("🔍 Entity Selection")

# 1. Customer Lookup (Mandatory) - Shows customer_id and customer_name
customers = get_customers()
if customers:
    customer_options = ["-- Select Customer --"] + [
        f"{c['customer_id']} - {c['customer_name']}" for c in customers
    ]
    
    # Check if customer changed - reset lower lookups
    current_customer_idx = 0
    if st.session_state.get('customer_id') and st.session_state.prev_customer != st.session_state.get('customer_id'):
        # Customer changed - reset network, site, link
        st.session_state.network_selected = False
        st.session_state.site_selected = False
        st.session_state.link_selected = False
        st.session_state.network_id = None
        st.session_state.site_id = None
        st.session_state.link_id = None
        st.session_state.prev_customer = st.session_state.get('customer_id')
    
    # Find current index
    if st.session_state.get('customer_id'):
        for i, c in enumerate(customers):
            if c['customer_id'] == st.session_state.customer_id:
                current_customer_idx = i + 1
                break
    
    selected_customer = st.sidebar.selectbox(
        "1️⃣ Customer (Required)",
        customer_options,
        index=current_customer_idx,
        key="customer_select"
    )
    
    if selected_customer != "-- Select Customer --":
        st.session_state.customer_selected = True
        # Extract customer_id from selection
        customer_id = int(selected_customer.split(" - ")[0])
        st.session_state.customer_id = customer_id
    else:
        st.session_state.customer_selected = False
        st.session_state.network_selected = False
        st.session_state.site_selected = False
        st.session_state.link_selected = False
        st.session_state.customer_id = None
        st.session_state.network_id = None
        st.session_state.site_id = None
        st.session_state.link_id = None
        st.warning("Please select a customer to continue.")
        st.stop()
else:
    st.sidebar.error("No customers found. Please run the entities pipeline first.")
    st.stop()

# 2. Network Lookup (Dependent on Customer)
if st.session_state.customer_selected:
    networks = get_networks(customer_id)
    if networks:
        network_options = ["-- Select Network --"] + [
            f"{n['network_id']} - {n['network_name']}" for n in networks
        ]
        
        # Check if network changed - reset site and link
        current_network_idx = 0
        if st.session_state.get('network_id') and st.session_state.prev_network != st.session_state.get('network_id'):
            # Network changed - reset site and link
            st.session_state.site_selected = False
            st.session_state.link_selected = False
            st.session_state.site_id = None
            st.session_state.link_id = None
            st.session_state.prev_network = st.session_state.get('network_id')
        
        # Find current index
        if st.session_state.get('network_id'):
            for i, n in enumerate(networks):
                if n['network_id'] == st.session_state.network_id:
                    current_network_idx = i + 1
                    break
        
        selected_network = st.sidebar.selectbox(
            "2️⃣ Network",
            network_options,
            index=current_network_idx,
            key="network_select"
        )
        
        if selected_network != "-- Select Network --":
            st.session_state.network_selected = True
            network_id = int(selected_network.split(" - ")[0])
            st.session_state.network_id = network_id
        else:
            st.session_state.network_selected = False
            st.session_state.site_selected = False
            st.session_state.site_id = None
    else:
        st.session_state.network_selected = False
        st.sidebar.warning("No networks found for this customer.")

# 3. Site Lookup (Dependent on Customer and Network)
if st.session_state.network_selected:
    sites = get_sites(customer_id, network_id)
    if sites:
        site_options = ["-- Select Site --"] + [
            f"{s['site_id']} - {s['site_name']}" for s in sites
        ]
        
        # Find current index
        current_site_idx = 0
        if st.session_state.get('site_id'):
            for i, s in enumerate(sites):
                if s['site_id'] == st.session_state.site_id:
                    current_site_idx = i + 1
                    break
        
        selected_site = st.sidebar.selectbox(
            "3️⃣ Site",
            site_options,
            index=current_site_idx,
            key="site_select"
        )
        
        if selected_site != "-- Select Site --":
            st.session_state.site_selected = True
            site_id = int(selected_site.split(" - ")[0])
            st.session_state.site_id = site_id
        else:
            st.session_state.site_selected = False
    else:
        st.session_state.site_selected = False
        st.sidebar.warning("No sites found for this network.")

# 4. Link Lookup (Dependent on Customer)
if st.session_state.customer_selected:
    links = get_links(customer_id)
    if links:
        link_options = ["-- Select Link --"] + [
            f"{l['link_id']} - {l['link_name']}" for l in links
        ]
        
        # Find current index
        current_link_idx = 0
        if st.session_state.get('link_id'):
            for i, l in enumerate(links):
                if l['link_id'] == st.session_state.link_id:
                    current_link_idx = i + 1
                    break
        
        selected_link = st.sidebar.selectbox(
            "4️⃣ Link",
            link_options,
            index=current_link_idx,
            key="link_select"
        )
        
        if selected_link != "-- Select Link --":
            st.session_state.link_selected = True
            link_id = int(selected_link.split(" - ")[0])
            st.session_state.link_id = link_id
        else:
            st.session_state.link_selected = False
    else:
        st.session_state.link_selected = False
        st.sidebar.warning("No links found for this customer.")

# Time window slider (common to all tabs)
st.sidebar.markdown("---")
time_window = st.sidebar.slider("Analysis Window (Hours)", 1, 168, 24)

# Display current selection summary
st.sidebar.markdown("### 📋 Selection Summary")
if st.session_state.customer_selected:
    st.sidebar.text(f"Customer ID: {st.session_state.get('customer_id', 'N/A')}")
if st.session_state.network_selected:
    st.sidebar.text(f"Network ID: {st.session_state.get('network_id', 'N/A')}")
if st.session_state.site_selected:
    st.sidebar.text(f"Site ID: {st.session_state.get('site_id', 'N/A')}")
if st.session_state.link_selected:
    st.sidebar.text(f"Link ID: {st.session_state.get('link_id', 'N/A')}")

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

# Get selected IDs for API calls
current_link_id = st.session_state.get('link_id', 1)
current_network_id = st.session_state.get('network_id', 1)

# --- TAB 1: Interference Analysis ---
with tab1:
    st.header("RF Interference Detection")
    if st.session_state.link_selected:
        if st.button("Run Detailed Interference Scan"):
            with st.spinner("Analyzing correlation patterns..."):
                try:
                    result = post_data(f"/analytics/interference/{current_link_id}", body={"time_window_hours": time_window})
                    if result and result.get("results"):
                        data = result["results"]
                        st.subheader(f"Results for Link {current_link_id}")
                        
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
    else:
        st.info("👈 Please select a Customer and Link from the sidebar to run interference analysis.")

# --- TAB 2: Traffic Trends ---
with tab2:
    st.header("Network Traffic Shifts")
    if st.session_state.network_selected:
        if st.button("Analyze Current Trends"):
            try:
                result = fetch_data(f"/analytics/traffic-trends/{current_network_id}")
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
    else:
        st.info("👈 Please select a Customer and Network from the sidebar to analyze traffic trends.")

# --- TAB 3: Capacity Prediction ---
with tab3:
    st.header("Future Capacity Forecasting")
    if st.session_state.network_selected:
        if st.button("Predict Capacity Needs"):
            try:
                result = fetch_data(f"/analytics/capacity-prediction/{current_network_id}")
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
    else:
        st.info("👈 Please select a Customer and Network from the sidebar to predict capacity.")

# --- TAB 4: Equipment Health ---
with tab4:
    st.header("Hardware Temperature Monitoring")
    if st.session_state.network_selected:
        if st.button("Check Temperature Spikes"):
            try:
                result = fetch_data(f"/analytics/equipment-temperature/{current_network_id}")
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
    else:
        st.info("👈 Please select a Customer and Network from the sidebar to check equipment health.")

# Footer
st.sidebar.markdown("---")
st.sidebar.caption("BCom AI Version 2.0.1")
st.sidebar.write(f"Last checked: {datetime.now().strftime('%H:%M:%S')}")
