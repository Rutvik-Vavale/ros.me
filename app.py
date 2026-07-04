import csv
import os
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone

import requests
import streamlit as st

st.set_page_config(
    page_title="ClimaSync",
    page_icon="🌡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

DEEP_STEEL_BLUE = "#224D7A"
FROST_CYAN = "#5AB3D5"
FLAME_ORANGE = "#ED6E41"
WARM_AMBER = "#F79E40"
PURE_WHITE = "#FFFFFF"
PURE_BLACK = "#000000"
SOFT_BORDER = "#DCE5EE"
SOFT_BG = "#F6FAFD"
COOL_BG = "#EEF8FC"
ALERT_BG = "#FFF3EE"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EMPLOYEES_F = os.path.join(BASE_DIR, "employees.csv")
ZONES_F = os.path.join(BASE_DIR, "zones.csv")
VOTES_F = os.path.join(BASE_DIR, "comfort_votes.csv")
PROFILES_F = os.path.join(BASE_DIR, "comfort_profiles.csv")
ZONE_ST_F = os.path.join(BASE_DIR, "zone_status.csv")
RFID_F = os.path.join(BASE_DIR, "rfid_log.csv")
MEETINGS_F = os.path.join(BASE_DIR, "meetings.csv")

LATITUDE = 22.3072
LONGITUDE = 73.1812
LOCATION = "LTTS Vadodara"
DRIFT = 0.25
ENGINE_INTERVAL = 30

FEEDBACK_MAP = {
    1: {"emoji": "🥶", "label": "Chill", "text": "Workspace feels too cold."},
    2: {"emoji": "😌", "label": "Cool", "text": "Slightly cool but manageable."},
    3: {"emoji": "🙂", "label": "Comfortable", "text": "Temperature feels balanced."},
    4: {"emoji": "😓", "label": "Warm", "text": "Temperature feels a bit warm."},
    5: {"emoji": "🥵", "label": "Too Hot", "text": "Workspace feels too hot."},
}


def load_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def append_csv(path, row, fieldnames):
    exists = os.path.exists(path) and os.path.getsize(path) > 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        if not exists:
            w.writeheader()
        w.writerow(row)


def get_employees():
    return {e["employee_id"]: e for e in load_csv(EMPLOYEES_F)}


def get_zones():
    return {z["zone_id"]: z for z in load_csv(ZONES_F)}


def get_zone_status():
    return {z["zone_id"]: z for z in load_csv(ZONE_ST_F)}


def get_profiles():
    return {p["employee_id"]: p for p in load_csv(PROFILES_F)}


def get_rfid_log():
    return load_csv(RFID_F)


def get_meetings():
    return load_csv(MEETINGS_F)


def current_occupancy():
    log = get_rfid_log()
    state = {}
    for row in log:
        eid = row["employee_id"]
        if row["event"] == "punch_in":
            state[eid] = row["zone_id"]
        elif row["event"] == "punch_out" and eid in state:
            del state[eid]
    occupancy = defaultdict(list)
    for eid, zid in state.items():
        occupancy[zid].append(eid)
    return dict(occupancy)


def who_is_in():
    log = get_rfid_log()
    state = {}
    for row in log:
        eid = row["employee_id"]
        if row["event"] == "punch_in":
            state[eid] = row["zone_id"]
        elif row["event"] == "punch_out" and eid in state:
            del state[eid]
    return state


def parse_iso_utc(ts: str):
    if not ts:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        ts = str(ts).strip()
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt
    except Exception:
        return datetime.min.replace(tzinfo=timezone.utc)


def ensure_climsync_favicon():
    svg_path = os.path.join(BASE_DIR, "Climsync-favicon.svg")
    if os.path.exists(svg_path):
        return svg_path
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
    <rect width="64" height="64" rx="16" fill="{PURE_WHITE}"/>
    <defs>
      <linearGradient id="cool" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="{FROST_CYAN}"/>
        <stop offset="100%" stop-color="{DEEP_STEEL_BLUE}"/>
      </linearGradient>
      <linearGradient id="warm" x1="1" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="{WARM_AMBER}"/>
        <stop offset="100%" stop-color="{FLAME_ORANGE}"/>
      </linearGradient>
    </defs>
    <circle cx="32" cy="32" r="24" fill="none" stroke="url(#cool)" stroke-width="6"/>
    <path d="M22 20c10-6 22 3 20 14-1 7-8 11-14 10 4-2 7-5 7-10 0-7-7-11-13-9z" fill="url(#cool)"/>
    <path d="M42 44c-10 6-22-3-20-14 1-7 8-11 14-10-4 2-7 5-7 10 0 7 7 11 13 9z" fill="url(#warm)"/>
    </svg>'''
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg)
    return svg_path


def inject_global_styles():
    st.markdown(
        f"""
        <style>
        #MainMenu {{visibility: hidden;}}
        footer {{visibility: hidden;}}
        header[data-testid="stHeader"] {{visibility: hidden;}}
        div[data-testid="stToolbar"] {{visibility: hidden;}}
        .stApp {{ background: {SOFT_BG}; }}
        .main .block-container {{
            max-width: 1480px;
            padding-top: 0.75rem;
            padding-left: 1.2rem;
            padding-right: 1.2rem;
            padding-bottom: 1.5rem;
        }}
        section[data-testid="stSidebar"] {{ background: {DEEP_STEEL_BLUE}; }}
        section[data-testid="stSidebar"] .stMetric {{
            background: rgba(255,255,255,.08) !important;
            border: 1px solid rgba(255,255,255,.12) !important;
            box-shadow: none !important;
        }}
        section[data-testid="stSidebar"] * {{ color: {PURE_WHITE} !important; }}
        .brand-logo-wrap {{
            background: transparent;
            padding: .2rem 0 .5rem 0;
            margin-bottom: .3rem;
        }}
        .hero-card {{
            background: {DEEP_STEEL_BLUE};
            border-radius: 24px;
            padding: 24px 26px;
            color: {PURE_WHITE};
            box-shadow: 0 16px 38px rgba(34,77,122,.18);
            margin-bottom: 16px;
        }}
        .hero-sub {{ opacity: .94; margin-top: 6px; font-size: .98rem; }}
        .chip {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            border-radius: 999px;
            padding: 8px 14px;
            background: rgba(255,255,255,.12);
            border: 1px solid rgba(255,255,255,.16);
            font-size: .82rem;
            margin-top: 14px;
        }}
        .pulse-dot {{
            width: 10px;
            height: 10px;
            border-radius: 50%;
            background: {FLAME_ORANGE};
            display: inline-block;
            box-shadow: 0 0 0 rgba(237,110,65,.6);
            animation: pulse 1.8s infinite;
        }}
        .section-title {{
            color: {DEEP_STEEL_BLUE};
            font-weight: 800;
            font-size: 1.08rem;
            margin: 0 0 12px 0;
        }}
        [data-testid="stMetric"] {{
            background: {PURE_WHITE};
            border: 1px solid {SOFT_BORDER};
            border-radius: 18px;
            padding: 14px 16px;
            box-shadow: 0 8px 24px rgba(34,77,122,.06);
            transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease;
            animation: floatUp .45s ease both;
        }}
        [data-testid="stMetric"]:hover {{
            transform: translateY(-3px);
            box-shadow: 0 14px 30px rgba(34,77,122,.12);
            border-color: {FROST_CYAN};
        }}
        .zone-card, .meeting-card, .feed-card, .white-card {{
            background: {PURE_WHITE};
            border: 1px solid {SOFT_BORDER};
            border-radius: 18px;
            padding: 18px;
            box-shadow: 0 8px 24px rgba(34,77,122,.06);
            transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease;
            animation: floatUp .5s ease both;
        }}
        .zone-card:hover, .meeting-card:hover, .feed-card:hover, .white-card:hover {{
            transform: translateY(-3px);
            box-shadow: 0 14px 30px rgba(34,77,122,.1);
            border-color: {FROST_CYAN};
        }}
        .minor {{ color: #5F6C78; font-size: .82rem; }}
        .status-pill {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 5px 10px;
            border-radius: 999px;
            font-size: .78rem;
            font-weight: 700;
            border: 1px solid rgba(34,77,122,.14);
            background: rgba(34,77,122,.04);
        }}
        .status-dot {{ width: 8px; height: 8px; border-radius: 50%; }}
        .status-dot-cooling {{ background: {FROST_CYAN}; box-shadow: 0 0 0 4px rgba(90,179,213,.18); }}
        .status-dot-heating {{ background: {FLAME_ORANGE}; box-shadow: 0 0 0 4px rgba(237,110,65,.18); }}
        .status-dot-off {{ background: #AAB4BF; box-shadow: 0 0 0 4px rgba(170,180,191,.14); }}
        .live-feed-head {{
            display:flex;
            align-items:center;
            gap:10px;
            margin:0 0 10px 0;
            color:{DEEP_STEEL_BLUE};
            font-weight:800;
        }}
        .feed-row {{ display:flex; align-items:flex-start; gap:10px; }}
        .feed-icon {{
            width: 28px; height: 28px; min-width: 28px;
            display:flex; align-items:center; justify-content:center;
            border-radius: 10px; font-size: .9rem; font-weight: 700;
        }}
        .feed-icon-engine {{ background: {COOL_BG}; color: {DEEP_STEEL_BLUE}; }}
        .feed-icon-feedback {{ background: #FFF5EA; color: {WARM_AMBER}; }}
        .feed-icon-rfid {{ background: #EEF3F8; color: {DEEP_STEEL_BLUE}; }}
        .discard-note {{ font-size: .78rem; color: #6B7783; margin-top: 6px; }}
        .ltts-caption {{ color: rgba(255,255,255,.88) !important; }}
        .warm-delta [data-testid="stMetricDelta"] > div {{ color: {FLAME_ORANGE} !important; }}
        @keyframes pulse {{
            0% {{ box-shadow: 0 0 0 0 rgba(237,110,65,.55); }}
            70% {{ box-shadow: 0 0 0 10px rgba(237,110,65,0); }}
            100% {{ box-shadow: 0 0 0 0 rgba(237,110,65,0); }}
        }}
        @keyframes floatUp {{
            from {{ opacity: 0; transform: translateY(10px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_logo_global():
    logo_candidates = [
        os.path.join(BASE_DIR, "Gemini_Generated_Image_cdtombcdtombcdto.png"),
        os.path.join(BASE_DIR, "ClimaSync-logo.png"),
        os.path.join(BASE_DIR, "ClimaSync-logo.jpg"),
    ]
    for path in logo_candidates:
        if os.path.exists(path):
            st.markdown('<div class="brand-logo-wrap">', unsafe_allow_html=True)
            st.image(path, use_container_width=True)
            st.markdown('</div>', unsafe_allow_html=True)
            return


@st.cache_resource
def get_engine_lock():
    return threading.Lock()


@st.cache_resource
def get_engine_thread():
    _ = get_engine_lock()
    t = threading.Thread(target=_engine_loop, daemon=True)
    t.start()
    return t


def init_session_state():
    defaults = {"meeting_runtime": {}, "last_bulk_action": ""}
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def fit_line(xs, ys):
    n = len(xs)
    xm, ym = sum(xs) / n, sum(ys) / n
    num = sum((x - xm) * (y - ym) for x, y in zip(xs, ys))
    den = sum((x - xm) ** 2 for x in xs)
    if den == 0:
        return 0.0, ym
    s = num / den
    return s, ym - s * xm


def run_comfort_model():
    votes = load_csv(VOTES_F)
    if not votes:
        return {}
    by_emp = defaultdict(list)
    meta = {}
    for v in votes:
        try:
            by_emp[v["employee_id"]].append((float(v["zone_temp_c"]), float(v["comfort_vote"])))
            meta[v["employee_id"]] = (v.get("name", v["employee_id"]), v["zone_id"])
        except (KeyError, ValueError):
            continue
    profiles = []
    for eid, pairs in sorted(by_emp.items()):
        xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
        n = len(xs)
        if n < 5:
            ideal = 23.5
            slope = 0.0
            conf = "low"
        else:
            s, ic = fit_line(xs, ys)
            ideal = round((3 - ic) / s, 2) if abs(s) > 1e-6 else sum(xs) / n
            ideal = max(18.0, min(30.0, ideal))
            slope = round(s, 3)
            conf = "high" if n >= 50 and abs(s) > 0.15 else "medium"
        name, zone_id = meta.get(eid, (eid, ""))
        profiles.append({
            "employee_id": eid,
            "name": name,
            "zone_id": zone_id,
            "sample_count": n,
            "learned_ideal_temp_c": ideal,
            "slope": slope,
            "confidence": conf,
        })
    save_csv(PROFILES_F, profiles, ["employee_id", "name", "zone_id", "sample_count", "learned_ideal_temp_c", "slope", "confidence"])
    return {p["employee_id"]: p for p in profiles}


def compute_group_target(employee_ids, profiles, fallback=23.5):
    temps = [float(profiles[e]["learned_ideal_temp_c"]) for e in employee_ids if e in profiles]
    if not temps:
        return fallback
    return round(sum(temps) / len(temps), 1)


def get_meeting_runtime_started(meeting_id):
    return bool(st.session_state.meeting_runtime.get(meeting_id, False))


def set_meeting_runtime_started(meeting_id, started):
    st.session_state.meeting_runtime[meeting_id] = bool(started)


def meeting_override_target(mtg, profiles):
    attendee_ids = [e for e in mtg.get("attendee_ids", "").split("|") if e]
    if not attendee_ids:
        return float(mtg.get("target_temp_c", 23.5) or 23.5)
    return compute_group_target(attendee_ids, profiles, fallback=23.5)


def discard_meeting(meeting_id):
    meetings = load_csv(MEETINGS_F)
    changed = False
    for mtg in meetings:
        if mtg["meeting_id"] == meeting_id:
            mtg["status"] = "discarded"
            changed = True
    if changed:
        save_csv(MEETINGS_F, meetings, ["meeting_id", "room_zone_id", "room_name", "title", "start_time_iso", "attendee_ids", "expected_count", "actual_count", "target_temp_c", "status"])
    st.session_state.meeting_runtime.pop(meeting_id, None)


def infer_operating_state(current_temp, target_temp, occupied_count):
    if occupied_count <= 0:
        return "off"
    if target_temp < current_temp - 0.2:
        return "cooling"
    if target_temp > current_temp + 0.2:
        return "heating"
    return "cooling"


def run_decision_engine(profiles=None):
    if profiles is None:
        profiles = {p["employee_id"]: p for p in load_csv(PROFILES_F)}
    occupancy = current_occupancy()
    zone_rows = load_csv(ZONE_ST_F)
    meetings = load_csv(MEETINGS_F)
    started_meetings = {m["room_zone_id"]: m for m in meetings if m.get("status") == "active" and get_meeting_runtime_started(m["meeting_id"])}
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for row in zone_rows:
        zid = row["zone_id"]
        present = occupancy.get(zid, [])
        count = len(present)
        if zid in started_meetings:
            mtg = started_meetings[zid]
            override_target = meeting_override_target(mtg, profiles)
            current = float(row["current_temp_c"]) if row["current_temp_c"] else override_target
            new_current = round(current + DRIFT * (override_target - current), 1)
            row["target_setpoint_c"] = override_target
            row["current_temp_c"] = new_current
            row["occupied_count"] = max(count, int(mtg.get("expected_count", 0) or 0))
            row["ac_status"] = infer_operating_state(new_current, override_target, row["occupied_count"])
            row["last_updated_iso"] = now_iso
            continue
        if count == 0:
            row["ac_status"] = "off"
            row["occupied_count"] = 0
            row["last_updated_iso"] = now_iso
        else:
            fallback = float(row["target_setpoint_c"]) if row["target_setpoint_c"] else 23.5
            target = compute_group_target(present, profiles, fallback)
            current = float(row["current_temp_c"]) if row["current_temp_c"] else target
            new_current = round(current + DRIFT * (target - current), 1)
            row["target_setpoint_c"] = target
            row["current_temp_c"] = new_current
            row["occupied_count"] = count
            row["ac_status"] = infer_operating_state(new_current, target, count)
            row["last_updated_iso"] = now_iso
    save_csv(ZONE_ST_F, zone_rows, ["zone_id", "zone_name", "current_temp_c", "target_setpoint_c", "occupied_count", "ac_status", "last_updated_iso"])
    updated_meetings = False
    in_now = who_is_in()
    for mtg in meetings:
        if mtg.get("status") != "active":
            continue
        actual_ids = [e for e in mtg["attendee_ids"].split("|") if e]
        confirmed = [e for e in actual_ids if e in in_now]
        mtg["actual_count"] = len(confirmed)
        if get_meeting_runtime_started(mtg["meeting_id"]):
            mtg["target_temp_c"] = meeting_override_target(mtg, profiles)
        elif confirmed:
            mtg["target_temp_c"] = compute_group_target(confirmed, profiles, fallback=23.5)
        updated_meetings = True
    if updated_meetings:
        save_csv(MEETINGS_F, meetings, ["meeting_id", "room_zone_id", "room_name", "title", "start_time_iso", "attendee_ids", "expected_count", "actual_count", "target_temp_c", "status"])


def _engine_loop():
    lock = get_engine_lock()
    while True:
        try:
            with lock:
                profiles = run_comfort_model()
                run_decision_engine(profiles)
        except Exception:
            pass
        time.sleep(ENGINE_INTERVAL)


def start_engine_if_needed():
    _ = get_engine_thread()


@st.cache_data(ttl=900)
def get_weather():
    try:
        url = f"https://api.open-meteo.com/v1/forecast?latitude={LATITUDE}&longitude={LONGITUDE}&current=temperature_2m,apparent_temperature,weather_code"
        r = requests.get(url, timeout=10)
        c = r.json().get("current", {})
        codes = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain", 80: "Rain showers", 95: "Thunderstorm"}
        return {"temp": c.get("temperature_2m"), "feels": c.get("apparent_temperature"), "desc": codes.get(c.get("weather_code"), "—"), "ok": True}
    except Exception:
        return {"temp": None, "feels": None, "desc": "—", "ok": False}


def get_script_url():
    try:
        return st.secrets.get("apps_script_url")
    except Exception:
        return None


def post_vote_to_sheet(payload):
    url = get_script_url()
    if not url:
        return
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception:
        pass


def get_activity_events(limit=12):
    events = []
    for row in get_rfid_log():
        dt = parse_iso_utc(row.get("timestamp_iso", ""))
        verb = "Punch In" if row.get("event") == "punch_in" else "Punch Out"
        events.append({"ts": dt, "kind": "RFID", "label": f"{verb} — {row.get('name', row.get('employee_id'))} @ {row.get('zone_id')}"})
    for row in load_csv(VOTES_F):
        dt = parse_iso_utc(row.get("submitted_at", ""))
        events.append({"ts": dt, "kind": "Feedback", "label": f"Comfort vote {row.get('comfort_vote')} ({row.get('comfort_label')}) — {row.get('name', '')} @ {row.get('zone_id')}"})
    for row in load_csv(ZONE_ST_F):
        dt = parse_iso_utc(row.get("last_updated_iso", ""))
        name = row.get("zone_name", row.get("zone_id"))
        events.append({"ts": dt, "kind": "Engine", "label": f"Engine update — {name}: {row.get('current_temp_c', '')}°C → target {row.get('target_setpoint_c', '')}°C"})
    events.sort(key=lambda e: e["ts"], reverse=True)
    return events[:limit]


def bulk_punch_all(employees, action="in"):
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    fields = ["employee_id", "name", "zone_id", "event", "timestamp_iso"]
    lock = get_engine_lock()
    current = who_is_in()
    with lock:
        for emp in employees.values():
            eid = emp["employee_id"]
            should_punch = (action == "in" and eid not in current) or (action == "out" and eid in current)
            if not should_punch:
                continue
            append_csv(RFID_F, {"employee_id": eid, "name": emp["name"], "zone_id": emp["zone_id"], "event": "punch_in" if action == "in" else "punch_out", "timestamp_iso": now_iso}, fields)
        run_decision_engine()


def status_chip(status: str):
    status = (status or "").lower()
    if status == "cooling":
        return '<div class="status-pill"><span class="status-dot status-dot-cooling"></span><span>Cooling</span></div>'
    if status == "heating":
        return '<div class="status-pill"><span class="status-dot status-dot-heating"></span><span>Heating</span></div>'
    return '<div class="status-pill"><span class="status-dot status-dot-off"></span><span>Unoccupied (Off)</span></div>'


def feed_icon(kind: str):
    if kind == "Engine":
        return '<div class="feed-icon feed-icon-engine">🌡️</div>'
    if kind == "Feedback":
        return '<div class="feed-icon feed-icon-feedback">💬</div>'
    return '<div class="feed-icon feed-icon-rfid">🪪</div>'


def render_zone_card(z):
    current = float(z.get("current_temp_c") or 23.5)
    target = float(z.get("target_setpoint_c") or 23.5)
    count = int(z.get("occupied_count") or 0)
    status = (z.get("ac_status") or "off").lower()
    name = z.get("zone_name", z.get("zone_id", "Zone"))
    delta = round(target - current, 1)
    target_color = FROST_CYAN if status == "cooling" else FLAME_ORANGE if status == "heating" else PURE_BLACK
    st.markdown(f'''
        <div class="zone-card">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
                <div style="font-weight:800;color:{DEEP_STEEL_BLUE};font-size:1rem;">{name}</div>
                <div>{status_chip(status)}</div>
            </div>
            <div class="minor" style="margin-top:6px;">Occupancy-aware HVAC zone</div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:16px;">
                <div><div class="minor">Current Temp</div><div style="font-size:1.65rem;font-weight:800;color:{PURE_BLACK};">{current:.1f}°C</div></div>
                <div><div class="minor">AI Target</div><div style="font-size:1.65rem;font-weight:800;color:{target_color};">{target:.1f}°C</div></div>
                <div><div class="minor">Occupancy</div><div style="font-size:1.65rem;font-weight:800;color:{PURE_BLACK};">{count}</div></div>
            </div>
            <div class="minor" style="margin-top:14px;">Delta to target: {delta:+.1f}°C</div>
        </div>
    ''', unsafe_allow_html=True)


def screen_feedback():
    st.markdown("## Comfort Feedback")
    st.markdown("Help ClimaSync learn how your workspace feels right now.")
    st.divider()
    employees = get_employees()
    zone_status = get_zone_status()
    if not employees:
        st.error("Employee directory not found. Ensure employees.csv is present.")
        return
    for k, v in [("fb_comfort", 3), ("fb_thanks", False), ("fb_submitted_name", "")]:
        if k not in st.session_state:
            st.session_state[k] = v
    if st.session_state.fb_thanks:
        st.markdown(f'''<div class="white-card" style="text-align:center;padding:40px;"><div style="font-size:4rem">✅</div><div style="font-size:1.8rem;font-weight:800;color:{DEEP_STEEL_BLUE};margin:12px 0">Thank you, {st.session_state.fb_submitted_name}!</div><div class="minor">Your feedback has been recorded for comfort model learning.</div></div>''', unsafe_allow_html=True)
        time.sleep(2)
        st.session_state.fb_thanks = False
        st.session_state.fb_comfort = 3
        st.session_state.fb_submitted_name = ""
        st.rerun()
    col1, col2 = st.columns([1, 1], gap="large")
    with col1:
        options = {f'{e["employee_id"]} — {e["name"]}': e for e in employees.values()}
        chosen_label = st.selectbox("Select your name", list(options.keys()))
        emp = options[chosen_label]
        zone_id = emp["zone_id"]
        zone_info = zone_status.get(zone_id, {})
        zone_temp = zone_info.get("current_temp_c", "—")
        zone_name = zone_info.get("zone_name", zone_id)
        st.markdown(f'''<div class="white-card"><div class="minor">Employee</div><div style="font-weight:800;color:{DEEP_STEEL_BLUE};">{emp['name']}</div><div class="minor" style="margin-top:8px;">Zone</div><div style="font-weight:700;">{zone_name}</div><div class="minor" style="margin-top:8px;">Current zone temperature</div><div style="font-size:1.6rem;font-weight:800;color:{FROST_CYAN};">{zone_temp}°C</div></div>''', unsafe_allow_html=True)
        st.slider("How comfortable is the temperature?", 1, 5, key="fb_comfort")
    with col2:
        sel = FEEDBACK_MAP[st.session_state.fb_comfort]
        st.markdown(f'''<div class="white-card" style="text-align:center;"><div style="font-size:4rem;line-height:1">{sel['emoji']}</div><div style="font-size:1.2rem;font-weight:800;color:{DEEP_STEEL_BLUE};margin:10px 0 4px">Level {st.session_state.fb_comfort}: {sel['label']}</div><div class="minor">{sel['text']}</div></div>''', unsafe_allow_html=True)
    if st.button("Submit Feedback", type="primary", use_container_width=True):
        weather = get_weather()
        now = datetime.now()
        vote_row = {"employee_id": emp["employee_id"], "name": emp["name"], "zone_id": zone_id, "date": now.date().isoformat(), "weekday": now.strftime("%A"), "time_slot": "morning" if now.hour < 13 else "afternoon", "submitted_at": now.isoformat(timespec="seconds"), "zone_temp_c": zone_temp, "outdoor_temp_c": weather["temp"] if weather["ok"] else "", "comfort_vote": st.session_state.fb_comfort, "comfort_label": sel["label"]}
        append_csv(VOTES_F, vote_row, ["employee_id", "name", "zone_id", "date", "weekday", "time_slot", "submitted_at", "zone_temp_c", "outdoor_temp_c", "comfort_vote", "comfort_label"])
        post_vote_to_sheet({"employeeId": emp["employee_id"], "employeeName": emp["name"], "zoneId": zone_id, "zoneTempC": zone_temp, "outdoorTempC": weather["temp"] if weather["ok"] else "Unavailable", "outdoorApparentTempC": weather["feels"] if weather["ok"] else "Unavailable", "outdoorWeatherCondition": weather["desc"], "tempFeedbackValue": st.session_state.fb_comfort, "tempFeedbackLabel": sel["label"], "emoji": sel["emoji"], "submittedAtISO": now.isoformat(), "submittedAtLocal": now.strftime("%Y-%m-%d %H:%M:%S"), "location": LOCATION})
        st.session_state.fb_submitted_name = emp["name"]
        st.session_state.fb_thanks = True
        st.rerun()


def screen_rfid():
    st.markdown("## RFID Simulator")
    st.markdown("Manage employee presence, bulk punch actions, and meeting controls.")
    st.divider()
    employees = get_employees()
    zones = get_zones()
    profiles = get_profiles()
    currently_in = who_is_in()
    meetings = get_meetings()
    active_meetings = [m for m in meetings if m.get("status") == "active"]
    top_left, top_mid, top_right = st.columns(3, gap="medium")
    top_left.metric("Employees Present", len(currently_in))
    top_mid.metric("Active Meetings", len(active_meetings))
    top_right.metric("Profiles Learned", len(profiles))
    st.markdown('<div class="section-title">Bulk RFID Controls</div>', unsafe_allow_html=True)
    bulk1, bulk2, bulk3 = st.columns([1, 1, 2], gap="medium")
    if bulk1.button("Punch All In", type="primary", use_container_width=True):
        bulk_punch_all(employees, action="in")
        st.session_state.last_bulk_action = f"All employees punched in at {datetime.now().strftime('%H:%M:%S')}"
        st.rerun()
    if bulk2.button("Punch All Out", use_container_width=True):
        bulk_punch_all(employees, action="out")
        st.session_state.last_bulk_action = f"All employees punched out at {datetime.now().strftime('%H:%M:%S')}"
        st.rerun()
    if st.session_state.last_bulk_action:
        bulk3.info(st.session_state.last_bulk_action)
    st.divider()
    rfid_col, meeting_col = st.columns([1, 1], gap="large")
    with rfid_col:
        st.markdown('<div class="section-title">Individual Access Controls</div>', unsafe_allow_html=True)
        emp_options = {f'{e["employee_id"]} — {e["name"]}': e for e in employees.values()}
        chosen = st.selectbox("Select employee", list(emp_options.keys()), key="rfid_emp_select")
        emp = emp_options[chosen]
        eid = emp["employee_id"]
        zone_id = emp["zone_id"]
        zone_name = zones.get(zone_id, {}).get("zone_name", zone_id)
        is_in = eid in currently_in
        s1, s2, s3 = st.columns(3, gap="medium")
        s1.metric("Seat", emp.get("seat_number", "—"))
        s2.metric("Zone", zone_name)
        s3.metric("Presence", "In Office" if is_in else "Absent")
        b1, b2 = st.columns(2, gap="medium")
        punch_in = b1.button("Punch In", type="primary", disabled=is_in, use_container_width=True)
        punch_out = b2.button("Punch Out", disabled=not is_in, use_container_width=True)
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rfid_fields = ["employee_id", "name", "zone_id", "event", "timestamp_iso"]
        lock = get_engine_lock()
        if punch_in:
            append_csv(RFID_F, {"employee_id": eid, "name": emp["name"], "zone_id": zone_id, "event": "punch_in", "timestamp_iso": now_iso}, rfid_fields)
            with lock:
                run_decision_engine()
            st.success(f"{emp['name']} punched in → {zone_name}")
            st.rerun()
        if punch_out:
            append_csv(RFID_F, {"employee_id": eid, "name": emp["name"], "zone_id": zone_id, "event": "punch_out", "timestamp_iso": now_iso}, rfid_fields)
            with lock:
                run_decision_engine()
            st.info(f"{emp['name']} punched out from {zone_name}")
            st.rerun()
    with meeting_col:
        st.markdown('<div class="section-title">Meeting Control Center</div>', unsafe_allow_html=True)
        meeting_rooms = {z["zone_id"]: z for z in zones.values() if z.get("zone_type") == "meeting_room"}
        room_options = {v["zone_name"]: k for k, v in meeting_rooms.items()}
        title = st.text_input("Meeting title", placeholder="e.g. Sprint Planning")
        room_label = st.selectbox("Room", list(room_options.keys()))
        room_zone_id = room_options[room_label]
        start_date = st.date_input("Date", value=datetime.now().date())
        start_time = st.time_input("Start time", value=datetime.now().replace(second=0, microsecond=0).time())
        all_emp_labels = [f'{e["employee_id"]} — {e["name"]}' for e in employees.values()]
        selected_labels = st.multiselect("Select attendees", all_emp_labels)
        attendee_ids = [lbl.split(" — ")[0] for lbl in selected_labels]
        if attendee_ids and profiles:
            preview_target = compute_group_target(attendee_ids, profiles)
            confirmed_in = [e for e in attendee_ids if e in currently_in]
            p1, p2, p3 = st.columns(3, gap="medium")
            p1.metric("Invited", len(attendee_ids))
            p2.metric("Already In Office", len(confirmed_in))
            p3.metric("Predicted Target", f"{preview_target}°C")
        if st.button("Book Meeting", type="primary", disabled=not bool(title and attendee_ids), use_container_width=True):
            start_iso = datetime.combine(start_date, start_time).isoformat()
            target = compute_group_target(attendee_ids, profiles) if profiles else 23.5
            confirmed_in = [e for e in attendee_ids if e in currently_in]
            mtg = {"meeting_id": str(uuid.uuid4())[:8], "room_zone_id": room_zone_id, "room_name": room_label, "title": title, "start_time_iso": start_iso, "attendee_ids": "|".join(attendee_ids), "expected_count": len(attendee_ids), "actual_count": len(confirmed_in), "target_temp_c": target, "status": "active"}
            append_csv(MEETINGS_F, mtg, ["meeting_id", "room_zone_id", "room_name", "title", "start_time_iso", "attendee_ids", "expected_count", "actual_count", "target_temp_c", "status"])
            set_meeting_runtime_started(mtg["meeting_id"], False)
            st.success(f"Meeting booked! Room will target {target}°C")
            st.rerun()
        st.markdown('<div class="section-title">Active Meetings</div>', unsafe_allow_html=True)
        active_meetings = [m for m in get_meetings() if m.get("status") == "active"]
        if active_meetings:
            lock = get_engine_lock()
            for m in active_meetings:
                started = get_meeting_runtime_started(m["meeting_id"])
                att_ids = [e for e in m["attendee_ids"].split("|") if e]
                confirmed = [e for e in att_ids if e in currently_in]
                live_target = meeting_override_target(m, profiles) if started else compute_group_target(confirmed, profiles) if confirmed and profiles else float(m.get("target_temp_c", 23.5))
                st.markdown(f'''<div class="meeting-card"><div style="display:flex;justify-content:space-between;align-items:center;"><div style="font-weight:800;color:{DEEP_STEEL_BLUE};font-size:1rem;">{m['title']}</div><div>{'<span class="status-pill"><span class="status-dot status-dot-cooling"></span><span>Cooling</span></span>' if started else '<span class="status-pill"><span class="status-dot status-dot-off"></span><span>Unoccupied (Off)</span></span>'}</div></div><div class="minor" style="margin-top:6px;">{m['room_name']} · {m['start_time_iso'][:16].replace('T',' ')}</div><div style="margin-top:12px;font-size:1.5rem;font-weight:800;color:{FROST_CYAN};">{live_target}°C</div><div class="minor">{len(confirmed)}/{int(m.get('expected_count', 0))} attendees in office</div></div>''', unsafe_allow_html=True)
                c1, c2, c3 = st.columns([1, 1, 1.2], gap="medium")
                if c1.button("Start Meeting", key=f"start_{m['meeting_id']}", disabled=started, use_container_width=True):
                    set_meeting_runtime_started(m["meeting_id"], True)
                    with lock:
                        run_decision_engine()
                    st.rerun()
                if c2.button("Stop Meeting", key=f"stop_{m['meeting_id']}", disabled=not started, use_container_width=True):
                    set_meeting_runtime_started(m["meeting_id"], False)
                    with lock:
                        run_decision_engine()
                    st.rerun()
                discard_confirm = c3.checkbox("Enable discard", key=f"confirm_discard_{m['meeting_id']}")
                discard_clicked = st.button("Discard", key=f"discard_{m['meeting_id']}", use_container_width=True, disabled=not discard_confirm)
                st.markdown('<div class="discard-note">Discard is gated behind confirmation to avoid accidental taps.</div>', unsafe_allow_html=True)
                if discard_clicked:
                    with lock:
                        discard_meeting(m["meeting_id"])
                        run_decision_engine()
                    st.warning(f"Meeting '{m['title']}' discarded.")
                    st.rerun()
                st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        else:
            st.info("No active meetings scheduled.")


def screen_dashboard():
    weather = get_weather()
    zone_status = get_zone_status()
    zones = get_zones()
    meetings = get_meetings()
    profiles = get_profiles()
    in_now = who_is_in()
    active_meetings = [m for m in meetings if m.get("status") == "active"]
    st.markdown(f'''<div class="hero-card"><div style="font-size:2rem;font-weight:900;">ClimaSync Live Dashboard</div><div class="hero-sub">Real-time occupancy, comfort intelligence, and meeting-room HVAC orchestration.</div><div class="chip"><span class="pulse-dot"></span> Live system feed running every {ENGINE_INTERVAL}s</div></div>''', unsafe_allow_html=True)
    k1, k2, k3, k4 = st.columns(4, gap="medium")
    k1.metric("Employees In Office", len(in_now))
    k2.metric("Active Meetings", len(active_meetings))
    k3.metric("Learned Profiles", len(profiles))
    with k4:
        st.markdown('<div class="warm-delta">', unsafe_allow_html=True)
        st.metric("Outdoor Temp", f"{weather['temp']}°C" if weather["ok"] else "—", delta=f"Feels {weather['feels']}°C" if weather["ok"] else None)
        st.markdown('</div>', unsafe_allow_html=True)
    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    open_floor_zones = [z for z in zone_status.values() if zones.get(z["zone_id"], {}).get("zone_type") == "open_floor"]
    meeting_zones = [z for z in zone_status.values() if zones.get(z["zone_id"], {}).get("zone_type") == "meeting_room"]
    left, right = st.columns([2.15, 1], gap="large")
    with left:
        st.markdown('<div class="section-title">Workspace Zones</div>', unsafe_allow_html=True)
        for i in range(0, len(open_floor_zones), 2):
            cols = st.columns(2, gap="medium")
            for j, z in enumerate(open_floor_zones[i:i+2]):
                with cols[j]:
                    render_zone_card(z)
            st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        st.markdown('<div class="section-title">Meeting Room Zones</div>', unsafe_allow_html=True)
        for i in range(0, len(meeting_zones), 2):
            cols = st.columns(2, gap="medium")
            for j, z in enumerate(meeting_zones[i:i+2]):
                with cols[j]:
                    render_zone_card(z)
            st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    with right:
        st.markdown('<div class="live-feed-head"><span class="pulse-dot"></span><span>Live Meeting Feed</span></div>', unsafe_allow_html=True)
        if active_meetings:
            for m in active_meetings:
                att_ids = [e for e in m["attendee_ids"].split("|") if e]
                confirmed = [e for e in att_ids if e in in_now]
                started = get_meeting_runtime_started(m["meeting_id"])
                live_target = meeting_override_target(m, profiles) if started else compute_group_target(confirmed, profiles) if confirmed and profiles else float(m.get("target_temp_c", 23.5))
                st.markdown(f'''<div class="meeting-card"><div style="font-weight:800;color:{DEEP_STEEL_BLUE};">{m['title']}</div><div class="minor" style="margin-top:4px;">{m['room_name']}</div><div class="minor">{m['start_time_iso'][:16].replace('T',' ')}</div><div style="margin-top:10px;font-size:1.35rem;font-weight:900;color:{FROST_CYAN if started else WARM_AMBER};">{live_target}°C</div><div class="minor">{len(confirmed)}/{int(m.get('expected_count', 0))} attendees in office · {'Started' if started else 'Waiting'}</div></div>''', unsafe_allow_html=True)
                st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        else:
            st.info("No active meetings right now.")
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        st.markdown('<div class="live-feed-head"><span class="pulse-dot"></span><span>Activity Feed</span></div>', unsafe_allow_html=True)
        events = get_activity_events(limit=12)
        if events:
            for e in events:
                ts_str = e["ts"].astimezone(timezone.utc).strftime("%H:%M:%S UTC")
                st.markdown(f'''<div class="feed-card"><div class="feed-row">{feed_icon(e['kind'])}<div><div style="font-weight:800;color:{DEEP_STEEL_BLUE};">{e['kind']}</div><div class="minor" style="margin-top:4px;">{e['label']}</div><div class="minor" style="margin-top:8px;">{ts_str}</div></div></div></div>''', unsafe_allow_html=True)
                st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        else:
            st.info("No recent activity yet.")
    st.markdown("""<script>setTimeout(function(){ window.location.reload(); }, 30000);</script>""", unsafe_allow_html=True)


def main():
    ensure_climsync_favicon()
    inject_global_styles()
    init_session_state()
    start_engine_if_needed()
    with st.sidebar:
        render_logo_global()
        st.markdown(f'''<div style="text-align:center;padding:4px 0 10px 0;"><div style="font-size:1.35rem;font-weight:900;color:{PURE_WHITE};">ClimaSync</div><div style="font-size:.82rem;opacity:.94;">HVAC Optimization Engine</div></div>''', unsafe_allow_html=True)
        st.divider()
        screen = st.radio("Navigation", ["📊 Dashboard", "🪪 RFID Simulator", "🌡️ Employee Feedback"], label_visibility="collapsed")
        st.divider()
        currently_in = who_is_in()
        occ = current_occupancy()
        s1, s2 = st.columns(2, gap="small")
        s1.metric("In Office", len(currently_in))
        s2.metric("Active Zones", sum(1 for v in occ.values() if v))
        st.markdown(f'<div class="ltts-caption" style="margin-top:.75rem;font-size:.86rem;">Engine interval: {ENGINE_INTERVAL}s</div>', unsafe_allow_html=True)
        st.markdown('<div class="ltts-caption" style="font-size:.86rem;">LTTS Vadodara</div>', unsafe_allow_html=True)
    if screen == "📊 Dashboard":
        screen_dashboard()
    elif screen == "🪪 RFID Simulator":
        screen_rfid()
    else:
        screen_feedback()


if __name__ == "__main__":
    main()