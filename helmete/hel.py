"""
Smart Helmet System — Dashboard
================================
Reads labeled serial output from the Arduino sketch:

    Alcohol : 230
    Accel : 9.81
    Pitch : 12.34
    Roll : -5.67
    Helmet : WORN / NOT WORN
    Vibration : 0 / 1
    LAT : 17.385000        (only when GPS fix)
    LNG : 78.486700
    GPS : NO FIX           (when no fix)
    WARNING: HELMET NOT WORN
    ALCOHOL DETECTED
    FATIGUE DETECTED
    ACCIDENT DETECTED

Install:
    pip install streamlit pyserial plotly pandas

Run:
    streamlit run smart_helmet_dashboard.py
"""

import streamlit as st
import serial
import serial.tools.list_ports
import threading
import time
import random
import math
from datetime import datetime
from collections import deque
import pandas as pd
import plotly.graph_objects as go

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Smart Helmet Monitor",
    page_icon="🪖",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Share+Tech+Mono&display=swap');
html,body,[class*="css"]{font-family:'Inter',sans-serif;background:#0b0e14;color:#cdd6f4;}

.metric-card{background:#11141d;border:1px solid #1e2336;border-radius:12px;
  padding:16px 18px 12px;position:relative;overflow:hidden;height:100px;}
.metric-card::before{content:'';position:absolute;top:0;left:0;right:0;
  height:3px;border-radius:12px 12px 0 0;}
.card-safe::before   {background:#a6e3a1;}
.card-warn::before   {background:#f9e2af;}
.card-danger::before {background:#f38ba8;}
.card-info::before   {background:#89b4fa;}
.card-grey::before   {background:#45475a;}

.metric-val  {font-family:'Share Tech Mono',monospace;font-size:1.7rem;
              font-weight:700;line-height:1;margin:6px 0 4px;}
.metric-unit {font-size:0.78rem;color:#6c7086;margin-left:3px;}
.metric-label{font-size:0.65rem;text-transform:uppercase;
              letter-spacing:.1em;color:#585b70;}
.metric-icon {font-size:1.2rem;opacity:.85;}

.alert-banner{border-radius:10px;padding:12px 18px;font-weight:700;
  font-size:1rem;margin-bottom:6px;display:flex;align-items:center;gap:10px;}
.alert-danger{background:#2c1520;border:1.5px solid #f38ba8;color:#f38ba8;}
.alert-warn  {background:#2c2510;border:1.5px solid #f9e2af;color:#f9e2af;}
.alert-safe  {background:#102014;border:1.5px solid #a6e3a1;color:#a6e3a1;}

.gps-box{background:#11141d;border:1px solid #1e2336;border-radius:12px;
  padding:12px 18px;margin-bottom:8px;}
.gps-fix  {color:#a6e3a1;font-weight:700;font-size:0.82rem;}
.gps-nofix{color:#f9e2af;font-weight:700;font-size:0.82rem;}
.gps-coord{font-family:'Share Tech Mono',monospace;font-size:1rem;
  margin:4px 0 0;color:#cdd6f4;}

.log-box{background:#0d1018;border:1px solid #1e2336;border-radius:8px;
  padding:10px 14px;font-family:'Share Tech Mono',monospace;
  font-size:0.72rem;max-height:260px;overflow-y:auto;}
.log-danger{color:#f38ba8;} .log-warn{color:#f9e2af;}
.log-ok{color:#a6e3a1;}     .log-info{color:#89b4fa;}

.section-head{font-size:0.65rem;text-transform:uppercase;letter-spacing:.12em;
  color:#585b70;border-bottom:1px solid #1e2336;padding-bottom:6px;margin:14px 0 10px;}

div[data-testid="stSidebar"]{background:#0d1018;border-right:1px solid #1e2336;}
</style>
""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
#  SHARED STATE  (persists across every Streamlit rerun)
# ══════════════════════════════════════════════════════════════════════════════
@st.cache_resource
def get_state():
    return {
        "running"      : False,
        "demo_mode"    : False,
        "thread"       : None,
        "data"         : dict(
            alcohol=0, accel=9.8, pitch=0.0, roll=0.0,
            helmet=True, vibration=False,
            lat=0.0, lon=0.0, gps_valid=False,
        ),
        "alerts"       : deque(maxlen=100),
        "total_alerts" : 0,
        "hist_alcohol" : deque(maxlen=60),
        "hist_accel"   : deque(maxlen=60),
        "hist_pitch"   : deque(maxlen=60),
        "hist_roll"    : deque(maxlen=60),
        "gps_trail"    : deque(maxlen=300),
        "last_raw"     : [],   # last 10 raw lines for debug
        "error"        : "",
    }

G = get_state()


# ══════════════════════════════════════════════════════════════════════════════
#  SERIAL LINE PARSER
#  Matches the exact Serial.print() format in your Arduino sketch
# ══════════════════════════════════════════════════════════════════════════════
def parse_block(lines: list[str]) -> dict | None:
    """
    Accumulate labeled lines between '---' dividers into one reading.
    Returns a dict when a complete block is ready, else None.
    """
    d = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("-") or line.startswith("=") or line.startswith("#"):
            continue

        lo = line.lower()

        if lo.startswith("alcohol"):
            try:   d["alcohol"] = int(line.split(":")[-1].strip())
            except: pass

        elif lo.startswith("accel"):
            try:   d["accel"] = float(line.split(":")[-1].strip())
            except: pass

        elif lo.startswith("pitch"):
            try:   d["pitch"] = float(line.split(":")[-1].strip())
            except: pass

        elif lo.startswith("roll"):
            try:   d["roll"] = float(line.split(":")[-1].strip())
            except: pass

        elif lo.startswith("helmet"):
            val = line.split(":")[-1].strip().upper()
            d["helmet"] = (val == "WORN")

        elif lo.startswith("vibration"):
            try:   d["vibration"] = int(line.split(":")[-1].strip()) != 0
            except: d["vibration"] = False

        elif lo.startswith("lat"):
            try:   d["lat"] = float(line.split(":")[-1].strip()); d["gps_valid"] = True
            except: pass

        elif lo.startswith("lng"):
            try:   d["lon"] = float(line.split(":")[-1].strip())
            except: pass

        elif "no fix" in lo:
            d["gps_valid"] = False

    return d if d else None


def detect_alert_line(line: str) -> tuple[str, str] | None:
    """Detect alert lines printed by triggerAlert() / helmet warning."""
    lo = line.strip().lower()
    if "alcohol detected"  in lo: return ("danger", f"🍺  ALCOHOL DETECTED")
    if "fatigue detected"  in lo: return ("warn",   f"😴  FATIGUE DETECTED")
    if "accident detected" in lo: return ("danger", f"🚨  ACCIDENT DETECTED")
    if "helmet not worn"   in lo: return ("danger", f"🪖  HELMET NOT WORN")
    return None


def push_data(d: dict, thr_alc: int, thr_accel: float):
    # Merge into global state (keep gps_valid sticky until next GPS line)
    cur = G["data"]
    merged = {**cur, **d}
    # gps_valid: only set True when LAT line arrives, False when NO FIX arrives
    if "gps_valid" not in d:
        merged["gps_valid"] = cur.get("gps_valid", False)
    G["data"] = merged

    G["hist_alcohol"].append(merged.get("alcohol", 0))
    G["hist_accel"].append(merged.get("accel", 9.8))
    G["hist_pitch"].append(merged.get("pitch", 0.0))
    G["hist_roll"].append(merged.get("roll", 0.0))

    if merged.get("gps_valid") and merged.get("lat", 0) != 0:
        G["gps_trail"].append((merged["lat"], merged["lon"]))

    ts = datetime.now().strftime("%H:%M:%S")

    # Auto-alerts from sensor values
    if not merged.get("helmet", True):
        G["alerts"].appendleft(("danger", f"🪖 {ts}  HELMET NOT WORN"))
        G["total_alerts"] += 1
    if merged.get("alcohol", 0) > thr_alc:
        G["alerts"].appendleft(("danger", f"🍺 {ts}  ALCOHOL {merged['alcohol']}"))
        G["total_alerts"] += 1
    if merged.get("accel", 0) > thr_accel:
        G["alerts"].appendleft(("danger", f"🚨 {ts}  HIGH ACCEL {merged['accel']:.1f} m/s²"))
        G["total_alerts"] += 1
    if merged.get("vibration", False):
        G["alerts"].appendleft(("danger", f"💥 {ts}  VIBRATION / ACCIDENT"))
        G["total_alerts"] += 1
    if abs(merged.get("pitch", 0)) > 45:
        G["alerts"].appendleft(("warn",   f"😴 {ts}  FATIGUE — Pitch {merged['pitch']:.1f}°"))
        G["total_alerts"] += 1


# ══════════════════════════════════════════════════════════════════════════════
#  THREADS
# ══════════════════════════════════════════════════════════════════════════════
def serial_thread_fn(port, baud, thr_alc, thr_accel):

    G["error"] = ""

    try:
        ser = serial.Serial(
            port=port,
            baudrate=baud,
            timeout=1
        )

        time.sleep(2)

        current_data = {}

        while G["running"]:

            try:

                raw = ser.readline() \
                    .decode("utf-8", errors="ignore") \
                    .strip()

                if not raw:
                    continue

                # Debug storage
                G["last_raw"].append(raw)

                if len(G["last_raw"]) > 20:
                    G["last_raw"].pop(0)

                print(raw)

                alert = detect_alert_line(raw)

                if alert:
                    ts = datetime.now().strftime("%H:%M:%S")

                    G["alerts"].appendleft(
                        (
                            alert[0],
                            f"{alert[1]} [{ts}]"
                        )
                    )

                    G["total_alerts"] += 1

                # ------------------------
                # Alcohol
                # ------------------------

                if raw.startswith("Alcohol"):

                    try:
                        current_data["alcohol"] = int(
                            raw.split(":")[1].strip()
                        )
                    except:
                        pass

                # ------------------------
                # Accel
                # ------------------------

                elif raw.startswith("Accel"):

                    try:
                        current_data["accel"] = float(
                            raw.split(":")[1].strip()
                        )
                    except:
                        pass

                # ------------------------
                # Pitch
                # ------------------------

                elif raw.startswith("Pitch"):

                    try:
                        current_data["pitch"] = float(
                            raw.split(":")[1].strip()
                        )
                    except:
                        pass

                # ------------------------
                # Roll
                # ------------------------

                elif raw.startswith("Roll"):

                    try:
                        current_data["roll"] = float(
                            raw.split(":")[1].strip()
                        )
                    except:
                        pass

                # ------------------------
                # Helmet
                # ------------------------

                elif raw.startswith("Helmet"):

                    val = raw.split(":")[1] \
                        .strip() \
                        .upper()

                    current_data["helmet"] = (
                        val == "WORN"
                    )

                # ------------------------
                # Vibration
                # ------------------------

                elif raw.startswith("Vibration"):

                    try:
                        current_data["vibration"] = (
                            int(
                                raw.split(":")[1]
                            ) > 0
                        )
                    except:
                        pass

                # ------------------------
                # LAT
                # ------------------------

                elif raw.startswith("LAT"):

                    try:

                        current_data["lat"] = float(
                            raw.split(":")[1]
                        )

                        current_data["gps_valid"] = True

                    except:
                        pass

                # ------------------------
                # LNG
                # ------------------------

                elif raw.startswith("LNG"):

                    try:

                        current_data["lon"] = float(
                            raw.split(":")[1]
                        )

                    except:
                        pass

                elif "NO FIX" in raw.upper():

                    current_data["gps_valid"] = False

                # ------------------------
                # End of block
                # ------------------------

                elif raw.startswith("---"):

                    if current_data:

                        push_data(
                            current_data,
                            thr_alc,
                            thr_accel
                        )

                        current_data = {}

            except Exception as e:

                G["error"] = str(e)

        ser.close()

    except Exception as e:

        G["error"] = str(e)

    finally:

        G["running"] = False


def demo_thread_fn(thr_alc, thr_accel):
    alcohol_val = 200
    base_lat, base_lon = 17.3850, 78.4867
    step = 0
    fatigue_step = 0

    while G["running"]:
        alcohol_val = max(50, min(1000, alcohol_val + random.randint(-40, 60)))
        step += 1
        fatigue_step = (fatigue_step + 1) % 30

        # Simulate fatigue (pitch > 45) every ~30 cycles for 3 seconds
        pitch_val = 50.0 if 27 <= fatigue_step <= 29 else random.uniform(-15, 15)
        accel_val = random.choice([9.8] * 18 + [28.0])   # rare spike

        d = dict(
            alcohol   = alcohol_val,
            accel     = round(accel_val, 2),
            pitch     = round(pitch_val, 2),
            roll      = round(random.uniform(-20, 20), 2),
            helmet    = random.choices([True, False], weights=[88, 12])[0],
            vibration = accel_val > 25,
            lat       = base_lat + step * 0.00004 + random.uniform(-0.00001, 0.00001),
            lon       = base_lon + step * 0.00003 + random.uniform(-0.00001, 0.00001),
            gps_valid = True,
        )
        G["last_raw"] = [
            "--------------------------------",
            f"Alcohol : {d['alcohol']}",
            f"Accel : {d['accel']}",
            f"Pitch : {d['pitch']}",
            f"Roll : {d['roll']}",
            f"Helmet : {'WORN' if d['helmet'] else 'NOT WORN'}",
            f"Vibration : {1 if d['vibration'] else 0}",
            f"LAT : {d['lat']:.6f}",
            f"LNG : {d['lon']:.6f}",
        ]
        push_data(d, thr_alc, thr_accel)
        time.sleep(1)


# ══════════════════════════════════════════════════════════════════════════════
#  SIDEBAR
# ══════════════════════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("### 🪖 Smart Helmet Monitor")
    st.divider()

    demo_toggle = st.toggle("🖥 Demo mode (no hardware)", value=G["demo_mode"])
    G["demo_mode"] = demo_toggle

    port_sel = "COM6"
    baud_sel = 115200

    if not demo_toggle:
        ports = []

        for p in serial.tools.list_ports.comports():

            ports.append(p.device)

            if "CH340" in p.description:
                port_sel = p.device
        if not ports:
            st.warning("No serial ports found. Connect ESP8266 or enable Demo mode.")
            ports = ["(none)"]
        port_sel = st.selectbox("Serial Port", ports)
        baud_sel = st.selectbox("Baud Rate", [115200, 9600, 57600], index=0)
        st.caption("Match `Serial.begin()` in Arduino — yours is 115200")

    st.divider()
    st.markdown("**Alert Thresholds**")
    thr_alc   = st.slider("Alcohol danger (raw ADC)", 100, 1023, 500, 10)
    thr_accel = st.slider("Accident accel (m/s²)",    10.0, 50.0, 25.0, 0.5)
    st.caption("Fatigue: auto-detected when |Pitch| > 45° for 5 s (mirrors Arduino logic)")

    st.divider()
    c1, c2 = st.columns(2)
    start_btn = c1.button("▶ Start", use_container_width=True, type="primary",
                           disabled=G["running"])
    stop_btn  = c2.button("⏹ Stop",  use_container_width=True,
                           disabled=not G["running"])
    st.button("🗑 Clear Log", use_container_width=True,
              on_click=lambda: (G["alerts"].clear(), G.__setitem__("total_alerts", 0)))

    if start_btn and not G["running"]:
        G["running"] = True
        G["alerts"].clear()
        G["gps_trail"].clear()
        G["total_alerts"] = 0
        G["error"] = ""
        G["last_raw"] = []

        if demo_toggle:
            t = threading.Thread(target=demo_thread_fn,
                                 args=(thr_alc, thr_accel), daemon=True)
        else:
            t = threading.Thread(target=serial_thread_fn,
                                 args=(port_sel, baud_sel, thr_alc, thr_accel),
                                 daemon=True)
        t.start()
        G["thread"] = t

    if stop_btn:
        G["running"] = False

    st.divider()
    st.caption(f"{'🟢 Running' if G['running'] else '🔴 Stopped'}")
    if G["last_raw"]:
        st.success("ESP32 Data Receiving")
    else:
        st.warning("Waiting for Serial Data...")
    st.caption(f"Total alerts: {G['total_alerts']}")
    if G["error"]:
        st.error(G["error"])


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN UI
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("## 🪖 Smart Helmet Safety Monitor")
st.caption(f"Live telemetry · {datetime.now().strftime('%d %b %Y  %H:%M:%S')}")

d = G["data"]

# ── GPS status bar ─────────────────────────────────────────────────────────────
if d.get("gps_valid") and d.get("lat", 0) != 0:
    gps_html = f"""<div class="gps-box">
      <div class="gps-fix">📡 GPS FIX — Live Location</div>
      <div class="gps-coord">{d['lat']:.6f}° N &nbsp;·&nbsp; {d['lon']:.6f}° E</div>
    </div>"""
else:
    gps_html = """<div class="gps-box">
      <div class="gps-nofix">⏳ GPS — Waiting for fix (point antenna at open sky)</div>
      <div class="gps-coord" style="color:#585b70">Location not available yet</div>
    </div>"""
st.markdown(gps_html, unsafe_allow_html=True)

# ── Alert banners ──────────────────────────────────────────────────────────────
any_alert = False

if not d.get("helmet", True):
    st.markdown('<div class="alert-banner alert-danger">🪖 HELMET NOT WORN — Rider unprotected!</div>', unsafe_allow_html=True)
    any_alert = True
if d.get("alcohol", 0) > thr_alc:
    st.markdown(f'<div class="alert-banner alert-danger">🍺 ALCOHOL DETECTED — ADC: {d["alcohol"]} (limit {thr_alc})</div>', unsafe_allow_html=True)
    any_alert = True
if d.get("accel", 0) > thr_accel or d.get("vibration", False):
    st.markdown(f'<div class="alert-banner alert-danger">🚨 ACCIDENT DETECTED — Accel: {d.get("accel",0):.1f} m/s²</div>', unsafe_allow_html=True)
    any_alert = True
if abs(d.get("pitch", 0)) > 45:
    st.markdown(f'<div class="alert-banner alert-warn">😴 FATIGUE — Pitch: {d.get("pitch",0):.1f}° (> 45°)</div>', unsafe_allow_html=True)
    any_alert = True

if not any_alert and G["running"]:
    st.markdown('<div class="alert-banner alert-safe">✅ All systems normal — Rider safe</div>', unsafe_allow_html=True)

# ── Metric cards ───────────────────────────────────────────────────────────────
def card(icon, label, value, unit, cls):
    return f"""<div class="metric-card {cls}">
      <div class="metric-icon">{icon}</div>
      <div class="metric-val">{value}<span class="metric-unit">{unit}</span></div>
      <div class="metric-label">{label}</div></div>"""

cols = st.columns(6)
pitch_v = d.get("pitch", 0)
roll_v  = d.get("roll", 0)
cards_data = [
    ("🪖", "Helmet",
     "WORN" if d.get("helmet", True) else "OFF", "",
     "card-safe" if d.get("helmet", True) else "card-danger"),

    ("🍺", "Alcohol (ADC)",
     d.get("alcohol", 0), "",
     "card-danger" if d.get("alcohol", 0) > thr_alc else "card-safe"),

    ("📐", "Accel",
     f"{d.get('accel', 0):.1f}", "m/s²",
     "card-danger" if d.get("accel", 0) > thr_accel else "card-info"),

    ("🔄", "Pitch",
     f"{pitch_v:.1f}", "°",
     "card-warn" if abs(pitch_v) > 45 else "card-info"),

    ("↔️", "Roll",
     f"{roll_v:.1f}", "°",
     "card-warn" if abs(roll_v) > 45 else "card-info"),

    ("💥", "Vibration",
     "YES" if d.get("vibration", False) else "NO", "",
     "card-danger" if d.get("vibration", False) else "card-safe"),
]
for col, (icon, label, val, unit, cls) in zip(cols, cards_data):
    col.markdown(card(icon, label, val, unit, cls), unsafe_allow_html=True)

# ── Charts ─────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-head">Sensor History</div>', unsafe_allow_html=True)

def sparkline(y_vals, color, title, threshold=None, threshold_color="#f38ba8", zero_line=False):
    fig = go.Figure()
    rgba = color.replace("rgb(", "rgba(").replace(")", ",0.12)")
    y = list(y_vals)
    fig.add_trace(go.Scatter(
        x=list(range(len(y))), y=y,
        mode="lines", line=dict(color=color, width=2),
        fill="tozeroy", fillcolor=rgba,
    ))
    if threshold is not None:
        fig.add_hline(y=threshold, line_dash="dot",
                      line_color=threshold_color, line_width=1)
    if zero_line:
        fig.add_hline(y=0, line_dash="dot", line_color="#45475a", line_width=1)
        fig.add_hline(y=45,  line_dash="dot", line_color="#f9e2af", line_width=1)
        fig.add_hline(y=-45, line_dash="dot", line_color="#f9e2af", line_width=1)
    fig.update_layout(
        title=dict(text=title, font=dict(size=11, color="#cdd6f4")),
        height=155, margin=dict(l=0, r=0, t=28, b=0),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(showticklabels=False, showgrid=False, zeroline=False),
        yaxis=dict(showgrid=True, gridcolor="#1e2336", zeroline=False,
                   tickfont=dict(size=9, color="#585b70")),
        showlegend=False,
    )
    return fig

ch1, ch2, ch3, ch4 = st.columns(4)
chart_defs = [
    (ch1, G["hist_alcohol"], "rgb(243,139,168)", "Alcohol (ADC)", thr_alc,   "#f38ba8", False),
    (ch2, G["hist_accel"],   "rgb(137,180,250)", "Accel (m/s²)",  thr_accel, "#f38ba8", False),
    (ch3, G["hist_pitch"],   "rgb(249,226,175)", "Pitch (°)",     None,      None,       True),
    (ch4, G["hist_roll"],    "rgb(166,227,161)", "Roll (°)",      None,      None,       True),
]
for col, hist, color, title, thr, tcol, zl in chart_defs:
    with col:
        if hist:
            st.plotly_chart(
                sparkline(hist, color, title, thr, tcol or "#f38ba8", zl),
                use_container_width=True, key=title)
        else:
            st.info("Waiting for data…")

# ── GPS Trail Map + Event Log ──────────────────────────────────────────────────
st.markdown('<div class="section-head">Live GPS Trail & Event Log</div>', unsafe_allow_html=True)
map_col, log_col = st.columns(2)

with map_col:
    trail = list(G["gps_trail"])
    if trail:
        fig_map = go.Figure()
        lats = [p[0] for p in trail]
        lons = [p[1] for p in trail]

        # Full trail
        fig_map.add_trace(go.Scattermapbox(
            lat=lats, lon=lons,
            mode="lines+markers",
            marker=dict(size=5, color="#89b4fa", opacity=0.55),
            line=dict(width=2, color="#89b4fa"),
            name="Trail",
        ))
        # Current position (red dot)
        fig_map.add_trace(go.Scattermapbox(
            lat=[lats[-1]], lon=[lons[-1]],
            mode="markers",
            marker=dict(size=14, color="#f38ba8"),
            name="Now",
        ))
        fig_map.update_layout(
            mapbox=dict(
                style="carto-darkmatter",
                center=dict(lat=lats[-1], lon=lons[-1]),
                zoom=15,
            ),
            height=300, margin=dict(l=0, r=0, t=0, b=0),
            paper_bgcolor="rgba(0,0,0,0)",
            legend=dict(font=dict(color="#cdd6f4"), bgcolor="rgba(0,0,0,0)"),
        )
        st.plotly_chart(fig_map, use_container_width=True, key="map")
        st.caption(f"📍 {lats[-1]:.6f}°N  {lons[-1]:.6f}°E  ·  {len(trail)} points")
    else:
        st.info("⏳ GPS trail will appear once a fix is obtained.")

with log_col:
    st.markdown("**Event Log**")
    al = list(G["alerts"])
    if al:
        rows = "".join(
            f'<div class="{"log-danger" if k=="danger" else "log-warn"}">{msg}</div>'
            for k, msg in al[:35]
        )
        st.markdown(f'<div class="log-box">{rows}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="log-box"><span class="log-info">No events yet…</span></div>',
                    unsafe_allow_html=True)

# ── Raw Serial Debug ───────────────────────────────────────────────────────────
with st.expander("🔧 Debug — Raw Serial Lines"):
    raw_lines = G["last_raw"]
    if raw_lines:
        st.code("\n".join(raw_lines), language="text")
    else:
        st.info("Nothing received yet. Check port and baud rate.")
    st.markdown("**Expected format from Arduino:**")
    st.code(
        "--------------------------------\n"
        "Alcohol : 230\n"
        "Accel : 9.81\n"
        "Pitch : 12.34\n"
        "Roll : -5.67\n"
        "Helmet : WORN\n"
        "Vibration : 0\n"
        "LAT : 17.385000\n"
        "LNG : 78.486700\n"
        "--------------------------------", language="text"
    )
    if G["error"]:
        st.error(G["error"])

# ── Auto-refresh while running ─────────────────────────────────────────────────
if G["running"]:
    time.sleep(1)
    st.rerun()
