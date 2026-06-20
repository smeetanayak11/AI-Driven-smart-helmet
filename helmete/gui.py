"""
Road Camera Helmet Detection System
Detects two-wheelers, checks for helmet usage, and triggers audio alerts.

Requirements:
    pip install streamlit opencv-python ultralytics pyttsx3 pygame numpy pillow

Run:
    streamlit run helmet_detection_app.py
"""

import streamlit as st
import cv2
import numpy as np
import threading
import time
import tempfile
import os
from datetime import datetime
from pathlib import Path
import io

# ── Page Config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Road Safety Helmet Detector",
    page_icon="🪖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS Styling ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@400;700&display=swap');

  html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

  .main { background: #0d1117; color: #e6edf3; }

  .hero {
    background: linear-gradient(135deg, #1a1f2e 0%, #0d1117 100%);
    border: 1px solid #21262d;
    border-radius: 12px;
    padding: 24px 32px;
    margin-bottom: 20px;
  }
  .hero h1 { font-size: 2rem; color: #58a6ff; margin: 0 0 4px; }
  .hero p  { color: #8b949e; margin: 0; font-size: 0.95rem; }

  .stat-card {
    background: #161b22;
    border: 1px solid #21262d;
    border-radius: 10px;
    padding: 18px;
    text-align: center;
  }
  .stat-val  { font-size: 2rem; font-weight: 700; font-family: 'JetBrains Mono'; }
  .stat-label{ color: #8b949e; font-size: 0.8rem; text-transform: uppercase; letter-spacing: .05em; }

  .alert-box {
    background: #2d1818;
    border: 2px solid #f85149;
    border-radius: 10px;
    padding: 14px 18px;
    color: #f85149;
    font-weight: 700;
    font-size: 1.1rem;
    animation: pulse 1s infinite;
  }
  .safe-box {
    background: #122318;
    border: 2px solid #3fb950;
    border-radius: 10px;
    padding: 14px 18px;
    color: #3fb950;
    font-weight: 700;
    font-size: 1.05rem;
  }
  @keyframes pulse {
    0%,100% { box-shadow: 0 0 0 0 rgba(248,81,73,.4); }
    50%      { box-shadow: 0 0 0 8px rgba(248,81,73,0); }
  }

  .log-entry {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.75rem;
    color: #8b949e;
    border-bottom: 1px solid #21262d;
    padding: 4px 0;
  }
  .log-alert { color: #f85149; }
  .log-safe  { color: #3fb950; }

  div[data-testid="stSidebar"] {
    background: #161b22;
    border-right: 1px solid #21262d;
  }

  .stButton > button {
    border-radius: 8px;
    font-weight: 600;
    transition: all .2s;
  }
</style>
""", unsafe_allow_html=True)

# ── Session State ──────────────────────────────────────────────────────────────
def init_state():
    defaults = dict(
        running=False,
        total_tw=0,
        helmet_count=0,
        no_helmet_count=0,
        alert_active=False,
        logs=[],
        frame_count=0,
        model=None,
        model_loaded=False,
    )
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

init_state()

# ── Load YOLO Model ────────────────────────────────────────────────────────────
@st.cache_resource(show_spinner=False)
def load_model():
    """Load YOLOv8 model (auto-downloads on first run)."""
    try:
        from ultralytics import YOLO
        model = YOLO("yolov8n.pt")   # nano — fastest; swap to yolov8s.pt for more accuracy
        return model, None
    except ImportError:
        return None, "ultralytics not installed — run: pip install ultralytics"
    except Exception as e:
        return None, str(e)

# ── Audio Alert ────────────────────────────────────────────────────────────────
_alert_lock = threading.Lock()
_last_alert  = 0

def speak_alert(message: str):
    """Non-blocking TTS + beep alert."""
    global _last_alert
    now = time.time()
    with _alert_lock:
        if now - _last_alert < 4:   # throttle: max once every 4 s
            return
        _last_alert = now

    def _run():
        # 1. Try pyttsx3 TTS
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 165)
            engine.setProperty("volume", 1.0)
            engine.say(message)
            engine.runAndWait()
            engine.stop()
            return
        except Exception:
            pass

        # 2. Fallback: system beep via pygame
        try:
            import pygame
            pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
            duration, freq = 0.4, 880          # 880 Hz beep
            samples = int(44100 * duration)
            t = np.linspace(0, duration, samples, False)
            wave = (np.sin(2 * np.pi * freq * t) * 32767).astype(np.int16)
            sound = pygame.sndarray.make_sound(wave)
            for _ in range(3):
                sound.play()
                time.sleep(0.5)
        except Exception:
            pass   # silent if neither library works

    threading.Thread(target=_run, daemon=True).start()

# ── Detection Logic ────────────────────────────────────────────────────────────
# COCO class IDs used by YOLOv8n
PERSON_ID      = 0
MOTORCYCLE_ID  = 3   # COCO: "motorcycle"  (includes scooters / two-wheelers)

# Helmet heuristic colours (HSV): dark/matte helmets + bright coloured helmets
HELMET_HSV_RANGES = [
    # Black/dark grey helmets
    ((0, 0, 0),     (180, 255, 80)),
    # Red helmets
    ((0, 120, 70),  (10, 255, 255)),
    ((170, 120, 70),(180, 255, 255)),
    # Blue helmets
    ((100, 80, 50), (130, 255, 255)),
    # White helmets
    ((0, 0, 200),   (180, 30, 255)),
]

def _helmet_by_color(head_roi: np.ndarray) -> bool:
    """Rough HSV heuristic: is there a helmet-coloured blob on the head ROI?"""
    if head_roi.size == 0:
        return False
    hsv  = cv2.cvtColor(head_roi, cv2.COLOR_BGR2HSV)
    mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
    for lo, hi in HELMET_HSV_RANGES:
        mask |= cv2.inRange(hsv, np.array(lo), np.array(hi))
    ratio = cv2.countNonZero(mask) / (head_roi.shape[0] * head_roi.shape[1] + 1e-6)
    return ratio > 0.25


def detect_frame(frame: np.ndarray, model) -> tuple[np.ndarray, bool, int, int]:
    """
    Run YOLO on a frame.
    Returns: annotated_frame, any_no_helmet, helmeted_count, no_helmet_count
    """
    results   = model(frame, verbose=False, conf=0.35)[0]
    boxes     = results.boxes
    h, w      = frame.shape[:2]

    persons    = []   # (x1,y1,x2,y2)
    two_wheels = []   # (x1,y1,x2,y2)

    for box in boxes:
        cls  = int(box.cls[0])
        conf = float(box.conf[0])
        x1, y1, x2, y2 = map(int, box.xyxy[0])
        if cls == PERSON_ID and conf > 0.40:
            persons.append((x1, y1, x2, y2))
        elif cls == MOTORCYCLE_ID and conf > 0.35:
            two_wheels.append((x1, y1, x2, y2))
            cv2.rectangle(frame, (x1, y1), (x2, y2), (200, 130, 50), 2)
            cv2.putText(frame, f"2-Wheeler {conf:.0%}", (x1, y1 - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 130, 50), 1)

    helmeted    = 0
    no_helmeted = 0
    any_no_helmet = False

    for (px1, py1, px2, py2) in persons:
        # Only check persons that overlap a two-wheeler region
        on_tw = any(
            not (px2 < tx1 or px1 > tx2 or py2 < ty1 or py1 > ty2)
            for (tx1, ty1, tx2, ty2) in two_wheels
        )
        if not on_tw and two_wheels:
            # If any two-wheelers present but person doesn't overlap, skip
            continue

        # Head ROI = top 30% of person bounding box
        head_y2 = py1 + max(1, int((py2 - py1) * 0.30))
        head_roi = frame[py1:head_y2, px1:px2]

        has_helmet = _helmet_by_color(head_roi)

        if has_helmet:
            helmeted += 1
            color  = (59, 185, 80)
            label  = "Helmet ✓"
        else:
            no_helmeted  += 1
            any_no_helmet = True
            color  = (60, 80, 248)
            label  = "NO HELMET !"

        cv2.rectangle(frame, (px1, py1), (px2, py2), color, 2)
        cv2.putText(frame, label, (px1, py1 - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        # Highlight head region
        cv2.rectangle(frame, (px1, py1), (px2, head_y2),
                      (0, 200, 255) if has_helmet else (0, 0, 230), 1)

    # Overlay stats
    ts = datetime.now().strftime("%H:%M:%S")
    cv2.putText(frame, f"[{ts}]  2W:{len(two_wheels)}  "
                       f"Helmet:{helmeted}  No-Helmet:{no_helmeted}",
                (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (240, 240, 240), 2)

    if any_no_helmet:
        cv2.putText(frame, "⚠ HELMET ALERT", (w - 240, 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 240), 2)

    return frame, any_no_helmet, helmeted, no_helmeted

# ── UI ─────────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="hero">
  <h1>🪖 Road Safety — Helmet Detection</h1>
  <p>Real-time two-wheeler camera surveillance · YOLOv8 detection · Voice + audio alarm</p>
</div>
""", unsafe_allow_html=True)

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ Configuration")
    source_type = st.radio("Video Source", ["Webcam", "Upload Video", "RTSP / URL"])

    cam_index = 0
    video_file = None
    rtsp_url   = ""

    if source_type == "Webcam":
        cam_index = st.number_input("Camera Index", 0, 10, 0, 1)

    elif source_type == "Upload Video":
        video_file = st.file_uploader("Upload MP4 / AVI", type=["mp4", "avi", "mov", "mkv"])

    else:
        rtsp_url = st.text_input("RTSP / HTTP URL",
                                  placeholder="rtsp://user:pass@192.168.1.x:554/stream")

    st.divider()
    st.markdown("### 🔊 Alert Settings")
    audio_enabled = st.toggle("Enable Audio Alert", value=True)
    alert_message = st.text_input("Alert Message",
                                   "Warning! Rider without helmet detected. Please wear a helmet.")
    skip_frames   = st.slider("Process every N frames", 1, 6, 2,
                               help="Higher = faster but may miss brief moments")

    st.divider()
    st.markdown("### 🎯 Detection")
    conf_threshold = st.slider("Confidence Threshold", 0.1, 0.9, 0.35, 0.05)
    show_all_persons = st.toggle("Show all persons (not just riders)", False)

    st.divider()
    col_s, col_e = st.columns(2)
    start_btn = col_s.button("▶ Start", use_container_width=True, type="primary")
    stop_btn  = col_e.button("⏹ Stop",  use_container_width=True)

    if start_btn:
        st.session_state.running      = True
        st.session_state.total_tw     = 0
        st.session_state.helmet_count = 0
        st.session_state.no_helmet_count = 0
        st.session_state.logs         = []
        st.session_state.frame_count  = 0

    if stop_btn:
        st.session_state.running = False

# ── Main Layout ────────────────────────────────────────────────────────────────
col_feed, col_info = st.columns([3, 1])

with col_feed:
    st.markdown("#### 📹 Live Camera Feed")
    frame_placeholder  = st.empty()
    status_placeholder = st.empty()

with col_info:
    st.markdown("#### 📊 Stats")
    stat_tw  = st.empty()
    stat_h   = st.empty()
    stat_nh  = st.empty()

    st.markdown("#### 🔔 Status")
    alert_placeholder = st.empty()

    st.markdown("#### 📋 Event Log")
    log_placeholder = st.empty()

# ── Load Model Banner ──────────────────────────────────────────────────────────
if not st.session_state.model_loaded:
    with st.spinner("Loading YOLOv8 model (first run downloads ~6 MB)…"):
        model, err = load_model()
        if err:
            st.error(f"Model load failed: {err}")
            st.stop()
        st.session_state.model        = model
        st.session_state.model_loaded = True

model = st.session_state.model

def render_stats():
    tw = st.session_state.total_tw
    h  = st.session_state.helmet_count
    nh = st.session_state.no_helmet_count
    stat_tw.markdown(f"""
    <div class="stat-card">
      <div class="stat-val" style="color:#58a6ff">{tw}</div>
      <div class="stat-label">Two-Wheelers</div>
    </div>""", unsafe_allow_html=True)
    stat_h.markdown(f"""
    <div class="stat-card" style="margin-top:10px">
      <div class="stat-val" style="color:#3fb950">{h}</div>
      <div class="stat-label">With Helmet</div>
    </div>""", unsafe_allow_html=True)
    stat_nh.markdown(f"""
    <div class="stat-card" style="margin-top:10px">
      <div class="stat-val" style="color:#f85149">{nh}</div>
      <div class="stat-label">Without Helmet</div>
    </div>""", unsafe_allow_html=True)


def render_logs():
    entries = st.session_state.logs[-18:]
    html = ""
    for entry in reversed(entries):
        cls  = "log-alert" if "NO HELMET" in entry else "log-safe"
        html += f'<div class="log-entry {cls}">{entry}</div>'
    log_placeholder.markdown(html, unsafe_allow_html=True)


# ── Detection Loop ─────────────────────────────────────────────────────────────
def run_detection():
    cap = None
    tmp_path = None

    try:
        if source_type == "Webcam":
            cap = cv2.VideoCapture(int(cam_index))

        elif source_type == "Upload Video":
            if video_file is None:
                status_placeholder.warning("Please upload a video file first.")
                st.session_state.running = False
                return
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=Path(video_file.name).suffix)
            tmp.write(video_file.read())
            tmp.flush()
            tmp_path = tmp.name
            tmp.close()
            cap = cv2.VideoCapture(tmp_path)

        else:   # RTSP
            if not rtsp_url.strip():
                status_placeholder.warning("Please enter a valid RTSP/HTTP URL.")
                st.session_state.running = False
                return
            cap = cv2.VideoCapture(rtsp_url.strip())

        if not cap.isOpened():
            status_placeholder.error("❌ Cannot open video source. Check index/path/URL.")
            st.session_state.running = False
            return

        frame_idx = 0

        while st.session_state.running:
            ret, frame = cap.read()
            if not ret:
                if source_type == "Upload Video":
                    # Loop uploaded video
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                status_placeholder.warning("⚠ Video stream ended or lost.")
                break

            frame_idx += 1
            st.session_state.frame_count += 1

            if frame_idx % skip_frames != 0:
                continue

            # Resize for speed
            h, w = frame.shape[:2]
            if w > 960:
                scale = 960 / w
                frame = cv2.resize(frame, (960, int(h * scale)))

            annotated, any_nh, helm, no_helm = detect_frame(frame, model)

            st.session_state.helmet_count    += helm
            st.session_state.no_helmet_count += no_helm
            st.session_state.alert_active     = any_nh

            ts = datetime.now().strftime("%H:%M:%S")
            if any_nh:
                st.session_state.logs.append(f"🚨 {ts} — NO HELMET detected (×{no_helm})")
                if audio_enabled:
                    speak_alert(alert_message)
                alert_placeholder.markdown(
                    '<div class="alert-box">🚨 ALERT — Rider WITHOUT Helmet!</div>',
                    unsafe_allow_html=True)
            elif helm > 0:
                st.session_state.logs.append(f"✅ {ts} — Rider with helmet (×{helm})")
                alert_placeholder.markdown(
                    '<div class="safe-box">✅ Rider wearing helmet — Safe</div>',
                    unsafe_allow_html=True)
            else:
                alert_placeholder.markdown(
                    '<div class="safe-box" style="color:#8b949e">🔍 Scanning…</div>',
                    unsafe_allow_html=True)

            # Convert BGR → RGB for Streamlit
            rgb = cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB)
            frame_placeholder.image(rgb, channels="RGB", use_container_width=True)

            render_stats()
            render_logs()

    finally:
        if cap:
            cap.release()
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
        st.session_state.running = False


# ── Idle State ─────────────────────────────────────────────────────────────────
if not st.session_state.running:
    render_stats()
    render_logs()

    # Show a placeholder graphic
    placeholder_img = np.zeros((360, 640, 3), dtype=np.uint8)
    placeholder_img[:] = (22, 27, 34)
    cv2.putText(placeholder_img, "Press  Start  to begin detection",
                (80, 185), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (88, 166, 255), 2)
    cv2.putText(placeholder_img, "Road Safety Helmet Detector",
                (110, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (80, 80, 100), 1)
    frame_placeholder.image(placeholder_img, channels="BGR", use_container_width=True)
    alert_placeholder.markdown(
        '<div class="safe-box" style="color:#8b949e">⏸ Detection paused</div>',
        unsafe_allow_html=True)
else:
    run_detection()
