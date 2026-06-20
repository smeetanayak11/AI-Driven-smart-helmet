import streamlit as st
import serial
import pandas as pd
import plotly.graph_objects as go
import pyttsx3
from datetime import datetime

st.set_page_config(
    page_title="AI Smart Helmet Dashboard",
    layout="wide"
)

# ---------- TTS ----------
engine = pyttsx3.init()

def speak(msg):
    engine.say(msg)
    engine.runAndWait()

# ---------- Serial ----------
try:
    ser = serial.Serial("COM7",115200,timeout=1)
except:
    ser = None

st.markdown("""
<style>
body{
background:#0b1020;
}
.big{
font-size:22px;
font-weight:bold;
}
</style>
""",unsafe_allow_html=True)

st.title("🛵 AI Smart Helmet Dashboard")

helmet_box = st.empty()

col1,col2 = st.columns(2)

alcohol_box = col1.empty()
heart_box = col2.empty()

speed_box = col1.empty()
fatigue_box = col2.empty()

accident_box = st.empty()

gps_box = st.empty()

gauge = st.empty()

while True:

    if ser:

        line = ser.readline().decode().strip()

        if line:

            data = line.split(",")

            if len(data)==8:

                helmet=int(data[0])
                alcohol=int(data[1])
                heart=int(data[2])
                speed=int(data[3])
                fatigue=int(data[4])
                accident=int(data[5])
                lat=data[6]
                lon=data[7]

                helmet_status = "WORN" if helmet else "NOT WORN"

                alcohol_status = (
                    "ALCOHOL DETECTED"
                    if alcohol>1500
                    else "SAFE"
                )

                accident_status = (
                    "ACCIDENT DETECTED"
                    if accident
                    else "NORMAL"
                )

                helmet_box.metric(
                    "Helmet Status",
                    helmet_status
                )

                alcohol_box.metric(
                    "Alcohol Status",
                    alcohol_status
                )

                heart_box.metric(
                    "Heart Rate",
                    f"{heart} BPM"
                )

                speed_box.metric(
                    "Vehicle Speed",
                    f"{speed} km/h"
                )

                fatigue_box.metric(
                    "Fatigue Level",
                    f"{fatigue}%"
                )

                accident_box.error(
                    f"🚨 {accident_status}"
                )

                gps_box.success(
                    f"📍 GPS : {lat}, {lon}"
                )

                fig = go.Figure(go.Indicator(
                    mode="gauge+number",
                    value=speed,
                    title={'text':"Vehicle Speed"},
                    gauge={
                        'axis':{'range':[0,120]}
                    }
                ))

                gauge.plotly_chart(
                    fig,
                    use_container_width=True
                )

                if accident:
                    speak("Accident detected")

                if alcohol > 1500:
                    speak("Alcohol detected")