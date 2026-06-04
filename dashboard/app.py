import streamlit as st
import requests
import os
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from streamlit_autorefresh import st_autorefresh

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="Purplle Intelligence", layout="wide", initial_sidebar_state="collapsed")

# --- Custom Premium CSS ---
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

/* Dark Mode Background */
.stApp {
    background: linear-gradient(135deg, #0f0c29, #302b63, #24243e);
    color: white;
}

/* Glassmorphism Metric Cards */
div[data-testid="metric-container"] {
    background: rgba(255, 255, 255, 0.05);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    border-radius: 15px;
    border: 1px solid rgba(255, 255, 255, 0.1);
    padding: 20px;
    box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.37);
    transition: transform 0.3s ease, box-shadow 0.3s ease;
}

div[data-testid="metric-container"]:hover {
    transform: translateY(-5px);
    box-shadow: 0 12px 40px 0 rgba(224, 82, 255, 0.2);
}

div[data-testid="metric-container"] > label {
    color: #bfa6ff !important;
    font-size: 1.1rem;
    font-weight: 600;
}

div[data-testid="metric-container"] > div {
    color: #ffffff !important;
    font-size: 2rem !important;
    font-weight: 700;
}

/* Anomaly Alert Styling */
.anomaly-card {
    background: rgba(255, 50, 50, 0.15);
    border-left: 5px solid #ff4b4b;
    padding: 15px;
    margin-bottom: 10px;
    border-radius: 5px;
    font-weight: 500;
    backdrop-filter: blur(5px);
    animation: pulse 2s infinite;
}

@keyframes pulse {
    0% { box-shadow: 0 0 0 0 rgba(255, 75, 75, 0.4); }
    70% { box-shadow: 0 0 0 10px rgba(255, 75, 75, 0); }
    100% { box-shadow: 0 0 0 0 rgba(255, 75, 75, 0); }
}

/* Headers */
h1, h2, h3 {
    background: -webkit-linear-gradient(#e052ff, #7e22ce);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    font-weight: 700 !important;
}
</style>
""", unsafe_allow_html=True)

# Main Dashboard
st.markdown("<h1>Live Store Intelligence</h1>", unsafe_allow_html=True)

col_store, col_empty = st.columns([1, 4])
with col_store:
    store_id = st.text_input("📍 Active Store", "STORE1")

# Auto-refresh every 5 seconds (5000 milliseconds)
count = st_autorefresh(interval=5000, limit=10000, key="datarefresh")

try:
    # Fetch Data
    metrics = requests.get(f"{API_URL}/stores/{store_id}/metrics").json()
    funnel = requests.get(f"{API_URL}/stores/{store_id}/funnel").json()
    heatmap = requests.get(f"{API_URL}/stores/{store_id}/heatmap").json()
    anomalies = requests.get(f"{API_URL}/stores/{store_id}/anomalies").json()

    # Metrics Row
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Unique Visitors", metrics.get("unique_visitors", 0))
    m2.metric("Conversion Rate", f"{metrics.get('conversion_rate', 0.0)}%")
    m3.metric("Avg Dwell (ms)", f"{metrics.get('avg_dwell_ms', 0.0):.0f}")
    m4.metric("POS Transactions", metrics.get("transactions", 0))

    st.markdown("<br>", unsafe_allow_html=True)
    
    # Charts Row
    c1, c2 = st.columns([1.5, 1])
    
    with c1:
        st.markdown("<h3>Conversion Funnel</h3>", unsafe_allow_html=True)
        # Parse funnel data for Plotly
        stages = ["Entry", "Zone Visit", "Billing Queue", "Purchase"]
        counts = [
            funnel["entry"]["count"],
            funnel["zone_visit"]["count"],
            funnel["billing_queue"]["count"],
            funnel["purchase"]["count"]
        ]
        
        fig_funnel = go.Figure(go.Funnel(
            y=stages,
            x=counts,
            textposition="inside",
            textinfo="value+percent initial",
            marker={"color": ["#8a2be2", "#9932cc", "#ba55d3", "#da70d6"]}
        ))
        fig_funnel.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font_color="white",
            margin=dict(t=20, b=20, l=20, r=20)
        )
        st.plotly_chart(fig_funnel, use_container_width=True)

    with c2:
        st.markdown("<h3>Anomalies & Alerts</h3>", unsafe_allow_html=True)
        active_anomalies = anomalies.get("anomalies", [])
        if not active_anomalies:
            st.markdown(
                "<div style='background: rgba(50,255,50,0.1); padding: 15px; border-left: 5px solid #00ff00; border-radius: 5px; color: #bcf5bc;'>"
                "✅ System Normal: No anomalies detected."
                "</div>", unsafe_allow_html=True
            )
        else:
            for anom in active_anomalies:
                st.markdown(f"<div class='anomaly-card'>🚨 {anom['description']}</div>", unsafe_allow_html=True)

    # Heatmap Row
    st.markdown("<h3>Zone Traffic Heatmap</h3>", unsafe_allow_html=True)
    hm_data = heatmap.get("heatmap", [])
    if hm_data:
        df_hm = pd.DataFrame(hm_data)
        fig_bar = px.bar(
            df_hm, x="zone_id", y=["frequency_normalized", "dwell_normalized"],
            barmode="group",
            labels={"value": "Normalized Score", "variable": "Metric", "zone_id": "Store Zone"},
            color_discrete_sequence=["#00d2ff", "#3a7bd5"]
        )
        fig_bar.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font_color="white"
        )
        st.plotly_chart(fig_bar, use_container_width=True)
    else:
        st.info("No zone heatmap data available yet.")

except requests.exceptions.ConnectionError:
    st.error("Cannot connect to Intelligence API. Ensure backend is running.")
except Exception as e:
    st.error(f"Dashboard Error: {str(e)}")
