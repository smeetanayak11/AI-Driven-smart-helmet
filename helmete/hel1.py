import streamlit as st
import pandas as pd
import serial
import plotly.graph_objects as go
from datetime import datetime
import time

# ==========================================
# PAGE CONFIG
# ==========================================

st.set_page_config(
    page_title="Smart Helmet Monitoring",
    page_icon="⛑️",
    layout="wide"
)

# ==========================================
# DARK THEME
# ==========================================

st.markdown("""
<style>

.stApp{
    background:#0f172a;
    color:white;
}

.card{
    background:#1e293b;
    padding:20px;
    border-radius:15px;
    text-align:center;
    border:1px solid #334155;
}

.title{
    text-align:center;
    color:#22d3ee;
    font-size:42px;
    font-weight:bold;
}

.status{
    font-size:26px;
    font-weight:bold;
}

</style>
""", unsafe_allow_html=True)

st.markdown(
'<p class="title">⛑️ SMART HELMET MONITORING SYSTEM</p>',
unsafe_allow_html=True
)

# ==========================================
# SERIAL CONNECTION
# ==========================================

PORT = "COM9"
BAUD = 115200

try:
    ser = serial.Serial(PORT, BAUD, timeout=1)
    st.success(f"Connected to {PORT}")
except Exception as e:
    st.error(f"Connection Error: {e}")
    st.stop()

# ==========================================
# SESSION STORAGE
# ==========================================

if "logs" not in st.session_state:
    st.session_state.logs = []

# ==========================================
# PLACEHOLDERS
# ==========================================

cards = st.empty()
chart_placeholder = st.empty()
map_placeholder = st.empty()
table_placeholder = st.empty()

while True:

    try:

        line = ser.readline().decode().strip()

        if not line:
            continue

        data = line.split(",")

        if len(data) != 8:
            continue

        alcohol = int(float(data[0]))
        accel = float(data[1])
        pitch = float(data[2])
        roll = float(data[3])

        helmet = int(data[4])
        vibration = int(data[5])

        lat = float(data[6])
        lng = float(data[7])

        alcohol_status = (
            "ALCOHOL DETECTED"
            if alcohol > 500 else "SAFE"
        )

        helmet_status = (
            "WORN"
            if helmet == 1 else "NOT WORN"
        )

        fatigue_status = (
            "FATIGUE"
            if abs(pitch) > 45 else "NORMAL"
        )

        accident_status = (
            "ACCIDENT"
            if accel > 25 or vibration == 1
            else "SAFE"
        )

        with cards.container():

            c1,c2,c3,c4 = st.columns(4)

            c1.metric(
                "Alcohol",
                alcohol,
                alcohol_status
            )

            c2.metric(
                "Helmet",
                helmet_status
            )

            c3.metric(
                "Fatigue",
                fatigue_status
            )

            c4.metric(
                "Accident",
                accident_status
            )

        st.session_state.logs.append({

            "Time":
            datetime.now().strftime("%H:%M:%S"),

            "Alcohol":
            alcohol,

            "Acceleration":
            accel,

            "Pitch":
            pitch,

            "Roll":
            roll,

            "Helmet":
            helmet_status,

            "Fatigue":
            fatigue_status,

            "Accident":
            accident_status,

            "Latitude":
            lat,

            "Longitude":
            lng
        })

        df = pd.DataFrame(
            st.session_state.logs
        )

        fig = go.Figure()

        fig.add_trace(
            go.Scatter(
                y=df["Alcohol"],
                name="Alcohol"
            )
        )

        fig.add_trace(
            go.Scatter(
                y=df["Acceleration"],
                name="Acceleration"
            )
        )

        fig.update_layout(
            template="plotly_dark",
            height=400,
            title="Live Sensor Monitoring"
        )

        chart_placeholder.plotly_chart(
            fig,
            use_container_width=True
        )

        st.subheader("📍 GPS Tracking")

        if lat != 0 and lng != 0:

            gps_df = pd.DataFrame({
                "lat":[lat],
                "lon":[lng]
            })

            map_placeholder.map(gps_df)

        if accident_status == "ACCIDENT":
            st.error("🚨 ACCIDENT DETECTED")

        if alcohol_status == "ALCOHOL DETECTED":
            st.error("🍺 ALCOHOL DETECTED")

        if fatigue_status == "FATIGUE":
            st.warning("😴 DRIVER FATIGUE DETECTED")

        table_placeholder.dataframe(
            df.tail(20),
            use_container_width=True
        )

        time.sleep(1)

    except Exception as e:
        st.error(str(e))
        break