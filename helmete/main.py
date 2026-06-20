import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
import random
import time

# ------------------------------------------------------
# PAGE CONFIGURATION
# ------------------------------------------------------
st.set_page_config(
    page_title="AI Smart Helmet Dashboard",
    page_icon="🪖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ------------------------------------------------------
# CUSTOM CSS
# ------------------------------------------------------
st.markdown(
    """
    <style>
    .main {
        background-color: #0F172A;
    }

    .stApp {
        background: linear-gradient(to right, #0f172a, #111827);
        color: white;
    }

    .metric-card {
        background-color: #1E293B;
        padding: 20px;
        border-radius: 15px;
        box-shadow: 0px 0px 15px rgba(0,0,0,0.3);
        text-align: center;
    }

    .big-font {
        font-size: 42px !important;
        font-weight: bold;
        color: #38BDF8;
    }

    .sub-font {
        font-size: 18px;
        color: #CBD5E1;
    }

    .alert-box {
        background-color: #7F1D1D;
        padding: 15px;
        border-radius: 10px;
        color: white;
        font-size: 18px;
        font-weight: bold;
    }

    .safe-box {
        background-color: #14532D;
        padding: 15px;
        border-radius: 10px;
        color: white;
        font-size: 18px;
        font-weight: bold;
    }
    </style>
    """,
    unsafe_allow_html=True
)

# ------------------------------------------------------
# SIDEBAR
# ------------------------------------------------------
st.sidebar.image(
    "https://cdn-icons-png.flaticon.com/512/2972/2972185.png",
    width=120
)

st.sidebar.title("Smart Helmet System")

menu = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "Live Monitoring",
        "Emergency Alerts",
        "GPS Tracking",
        "AI Analytics",
        "System Logs"
    ]
)

st.sidebar.markdown("---")
st.sidebar.success("System Connected")

# ------------------------------------------------------
# SIMULATED SENSOR DATA
# ------------------------------------------------------
helmet_status = random.choice(["WORN", "NOT WORN"])
alcohol_status = random.choice(["SAFE", "ALCOHOL DETECTED"])
accident_status = random.choice(["NO ACCIDENT", "ACCIDENT DETECTED"])
fatigue_level = random.randint(10, 95)
heart_rate = random.randint(65, 120)
speed = random.randint(20, 120)
latitude = 17.3297
longitude = 76.8343

# ------------------------------------------------------
# HEADER
# ------------------------------------------------------
st.markdown(
    """
    <div style='text-align:center;'>
        <p class='big-font'>🪖 AI-Driven Smart Helmet Dashboard</p>
        <p class='sub-font'>Real-Time Emergency Monitoring & Intelligent Rider Safety System</p>
    </div>
    """,
    unsafe_allow_html=True
)

st.markdown("---")

# ------------------------------------------------------
# DASHBOARD PAGE
# ------------------------------------------------------
if menu == "Dashboard":

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Helmet Status", helmet_status)

    with col2:
        st.metric("Alcohol Status", alcohol_status)

    with col3:
        st.metric("Heart Rate", f"{heart_rate} BPM")

    with col4:
        st.metric("Vehicle Speed", f"{speed} km/h")

    st.markdown("---")

    left, right = st.columns([2, 1])

    with left:
        st.subheader("Live Sensor Analytics")

        sensor_data = pd.DataFrame({
            "Time": list(range(1, 21)),
            "Acceleration": np.random.randint(10, 100, 20),
            "Vibration": np.random.randint(5, 80, 20),
            "Fatigue": np.random.randint(20, 90, 20)
        })

        fig = px.line(
            sensor_data,
            x="Time",
            y=["Acceleration", "Vibration", "Fatigue"],
            template="plotly_dark",
            title="Real-Time Sensor Monitoring"
        )

        st.plotly_chart(fig, use_container_width=True)

    with right:
        st.subheader("System Status")

        if accident_status == "ACCIDENT DETECTED":
            st.markdown(
                "<div class='alert-box'>🚨 Emergency Detected!</div>",
                unsafe_allow_html=True
            )
        else:
            st.markdown(
                "<div class='safe-box'>✅ Rider Safe</div>",
                unsafe_allow_html=True
            )

        st.markdown("### AI Safety Score")
        st.progress(random.randint(60, 100))

        st.markdown("### Fatigue Level")
        st.progress(fatigue_level)

# ------------------------------------------------------
# LIVE MONITORING PAGE
# ------------------------------------------------------
elif menu == "Live Monitoring":

    st.subheader("📡 Live Rider Monitoring")

    col1, col2 = st.columns(2)

    with col1:
        st.info(f"Helmet Status : {helmet_status}")
        st.warning(f"Alcohol Status : {alcohol_status}")
        st.success(f"Heart Rate : {heart_rate} BPM")

    with col2:
        st.info(f"Vehicle Speed : {speed} km/h")
        st.warning(f"Fatigue Level : {fatigue_level}%")
        st.error(f"Accident Status : {accident_status}")

    gauge = go.Figure(go.Indicator(
        mode = "gauge+number",
        value = speed,
        title = {'text': "Vehicle Speed"},
        gauge = {'axis': {'range': [0, 150]}}
    ))

    gauge.update_layout(template="plotly_dark")

    st.plotly_chart(gauge, use_container_width=True)

# ------------------------------------------------------
# EMERGENCY ALERTS PAGE
# ------------------------------------------------------
elif menu == "Emergency Alerts":

    st.subheader("🚨 Emergency Alert System")

    if accident_status == "ACCIDENT DETECTED":

        st.error("Accident Detected! Emergency Message Sent")

        st.markdown(
            f"""
            ### Alert Information

            - Rider Status : Critical
            - GPS Location : {latitude}, {longitude}
            - Time : {datetime.now()}
            - Emergency Contact : Alert Sent
            """
        )

    else:
        st.success("No emergency detected.")

# ------------------------------------------------------
# GPS TRACKING PAGE
# ------------------------------------------------------
elif menu == "GPS Tracking":

    st.subheader("🗺 Live GPS Tracking")

    map_data = pd.DataFrame({
        'lat': [latitude],
        'lon': [longitude]
    })

    st.map(map_data)

    st.markdown(
        f"""
        ### Current Rider Location

        - Latitude : {latitude}
        - Longitude : {longitude}
        - City : Gulbarga
        - Status : Active Tracking
        """
    )

# ------------------------------------------------------
# AI ANALYTICS PAGE
# ------------------------------------------------------
elif menu == "AI Analytics":

    st.subheader("🤖 AI Safety Analytics")

    ai_data = pd.DataFrame({
        "Safety Parameter": [
            "Helmet Detection",
            "Alcohol Detection",
            "Fatigue Monitoring",
            "Accident Prediction",
            "GPS Tracking"
        ],
        "Accuracy": [98, 96, 94, 97, 99]
    })

    fig2 = px.bar(
        ai_data,
        x="Safety Parameter",
        y="Accuracy",
        color="Accuracy",
        template="plotly_dark",
        title="AI Module Performance"
    )

    st.plotly_chart(fig2, use_container_width=True)

    st.markdown("---")

    st.write("### AI Decision Engine")

    prediction = random.choice([
        "Safe Riding",
        "Fatigue Warning",
        "Alcohol Risk",
        "Potential Accident"
    ])

    st.success(f"AI Prediction : {prediction}")

# ------------------------------------------------------
# SYSTEM LOGS PAGE
# ------------------------------------------------------
elif menu == "System Logs":

    st.subheader("📜 System Activity Logs")

    logs = pd.DataFrame({
        "Time": pd.date_range(start='2025-01-01', periods=10, freq='H'),
        "Event": [
            "Helmet Worn",
            "GPS Updated",
            "Alcohol Check",
            "Sensor Synced",
            "Fatigue Warning",
            "Normal Ride",
            "Location Updated",
            "Helmet Removed",
            "Accident Alert",
            "Emergency SMS Sent"
        ]
    })

    st.dataframe(logs, use_container_width=True)

st.markdown("---")

st.markdown(
    """
    <div style='text-align:center;color:gray;'>
        AI-Driven Smart Helmet with Web Dashboard & Real-Time Emergency System<br>
        Developed Using Python, Streamlit, AI & IoT
    </div>
    """,
    unsafe_allow_html=True
)