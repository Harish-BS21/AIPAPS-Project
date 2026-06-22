import streamlit as st  # pyre-ignore
import pandas as pd  # pyre-ignore
import json
import datetime
import os
import time
import random
import threading

# Auto-refresh interval
REFRESH_INTERVAL_MS = 1000

st.set_page_config(page_title="AIPAPS ATC Radar", layout="wide", initial_sidebar_state="collapsed")

# Custom CSS for ATC Look
st.markdown("""
    <style>
    /* GLOBAL DARK MODE & FONT */
    @import url('https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@500;700&display=swap');
    
    .stApp {
        background-color: #000000 !important;
        font-family: 'Roboto Mono', monospace;
        color: #00ff00;
    }
    
    /* HIDE STREAMLIT ELEMENTS */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* HEADERS */
    h1, h2, h3 {
        color: #00ff00 !important;
        text-transform: uppercase;
        letter-spacing: 2px;
        text-shadow: 0 0 8px #00ff00;
        font-weight: 700;
        border-bottom: 2px solid #004400;
        padding-bottom: 5px;
    }
    
    /* RADAR SCOPE CONTAINER */
    .element-container {
        /* This targets the plotly/deckgl chart container usually */
    }

    /* STATUS BOARD / FLIGHT STRIPS */
    .metric-box {
        background-color: #111111;
        border: 1px solid #004400;
        color: #00ff00;
        padding: 5px 10px;
        margin-bottom: 8px;
        border-left: 5px solid #00ff00; /* Strip indicator */
        font-size: 0.9em;
        box-shadow: 0 0 5px rgba(0, 255, 0, 0.2);
    }
    .metric-box-alert {
        background-color: #220000;
        border: 1px solid red;
        color: red;
        border-left: 5px solid red;
        animation: blink-border 1s infinite alternate;
    }
    
    /* ALERT BANNERS */
    .alert-banner {
        background-color: #ff0000;
        color: white;
        text-align: center;
        padding: 10px;
        font-weight: bold;
        font-size: 1.2em;
        text-transform: uppercase;
        animation: blink-bg 0.5s infinite alternate;
        border: 2px solid white;
    }
    
    .runway-status-safe {
        background-color: #002200;
        color: #00ff00;
        border: 1px solid #00ff00;
        text-align: center;
        padding: 5px;
        font-weight: bold;
    }
    .runway-status-unsafe {
        background-color: #330000;
        color: red;
        border: 1px solid red;
        text-align: center;
        padding: 5px;
        font-weight: bold;
        animation: blink-text 0.5s infinite;
    }

    /* ANIMATIONS */
    @keyframes blink-bg { from { opacity: 1; } to { opacity: 0.7; } }
    @keyframes blink-text { from { opacity: 1; } to { opacity: 0.4; } }
    @keyframes blink-border { from { border-color: red; } to { border-color: yellow; } }

    /* DATAFRAME TABLES */
    .stDataFrame {
        border: 1px solid #004400;
    }
    </style>
    """, unsafe_allow_html=True)

st.title("📡 AIPAPS LIVE RADAR FEED")

dashboard_file = os.path.join(os.path.dirname(__file__), "dashboard_data.json")

def load_data():
    if not os.path.exists(dashboard_file):
        return {"aircraft": [], "alerts": [], "acars_sent": [], "weather": {}}
    try:
        with open(dashboard_file, "r") as f:
            return json.load(f)
    except:
        return {"aircraft": [], "alerts": [], "acars_sent": [], "weather": {}}

data = load_data()



# --- Layout ---
# Determine Runway Status
alerts = data.get("alerts", [])
display_aircraft = data.get("aircraft", []) # Moved up
critical_alerts = [a for a in alerts if a['priority'] == 'CRITICAL']
directive_alerts = [a for a in alerts if a['priority'] == 'DIRECTIVE']
runway_occupied = any(a['conflict_type'] == 'RUNWAY_OCCUPIED' for a in alerts)

col_map, col_info = st.columns([3, 1])

with col_map:
    # Determine Airport Name
    airport_name = "RADAR DISPLAY (Initializing...)"
    
    # Check average position
    if display_aircraft:
         df_check = pd.DataFrame(display_aircraft)
         avg_lat = df_check['lat'].mean()
         if 35.0 < avg_lat < 36.0: airport_name = "RADAR DISPLAY (HANEDA EX 34R)"
         elif 30.0 < avg_lat < 31.0: airport_name = "RADAR DISPLAY (AUSTIN KAUS 18L)"
         elif 19.0 < avg_lat < 20.0: airport_name = "RADAR DISPLAY (MUMBAI VABB 27)"
         
    st.subheader(airport_name)
    
    # Critical Alert Banner
    if critical_alerts:
        for alert in critical_alerts:
            # Using new 'alert-banner' class
            st.markdown(f"""
            <div class="alert-banner">
                🚨 CRITICAL ALERT: {alert['conflict_type']} 🚨<br>
                ACTION: {alert['action']} | TARGET: {alert['recipient']}
            </div>
            """, unsafe_allow_html=True)
            
    display_aircraft = data.get("aircraft", []) # Ensure fresh reference
    
    if display_aircraft:
        df = pd.DataFrame(display_aircraft)
        
        # --- SMART CENTERING ---
        avg_lat = df['lat'].mean()
        avg_lon = df['lon'].mean()
        
        center_lat = avg_lat
        center_lon = avg_lon
        zoom_level = 13.5
        
        # Snap to Airport Centers (prevents jitter)
        if 35.4 < avg_lat < 35.6: # Haneda
             center_lat = 35.5226; center_lon = 139.7923; zoom_level = 14
        elif 30.1 < avg_lat < 30.3: # Austin
             center_lat = 30.1945; center_lon = -97.6699; zoom_level = 14
        elif 19.0 < avg_lat < 19.2: # Mumbai
             center_lat = 19.0887; center_lon = 72.8688; zoom_level = 14
             
        import pydeck as pdk  # pyre-ignore
        import math
        
        # --- PREPARE ATC DATA ---
        # 1. formatted_label: Data Block
        # Format: CALLSIGN
        #         ALT(FL)  SPD(x10)
        df['fl'] = (df['alt'] / 100).astype(int)
        df['spd_tens'] = (df['speed'] / 10).astype(int)
        df['label'] = df.apply(lambda x: f"{x['callsign']}\n{x['fl']:03d}  {x['spd_tens']:02d}", axis=1)
        
        # 2. Velocity Vectors (Heading Line)
        # Length proportional to speed or fixed visual length
        # Let's use a fixed length ~2km projected
        def get_vector_end(row):
            # Heading 0 = North, 90 = East
            # Math Angle (from East, CCW): 90 - Heading
            angle_rad = math.radians(90 - row['heading'])
            scale = 0.02 # approx 2km depending on zoom
            # Adjust scaling for lat/lon aspect ratio at ~30 deg lat
            d_lat = scale * math.sin(angle_rad)
            d_lon = scale * math.cos(angle_rad) / math.cos(math.radians(row['lat']))
            return pd.Series([row['lat'] + d_lat, row['lon'] + d_lon])

        df[['vec_lat', 'vec_lon']] = df.apply(get_vector_end, axis=1)

        # --- LAYERS ---
        
        view_state = pdk.ViewState(
            latitude=center_lat,
            longitude=center_lon,
            zoom=zoom_level,
            pitch=0,
        )

        # Layer 1: Velocity Vector (Green Line)
        layer_vector = pdk.Layer(
            "LineLayer",
            df,
            get_source_position='[lon, lat]',
            get_target_position='[vec_lon, vec_lat]',
            get_color='[0, 255, 0, 200]',
            get_width=3,
        )
        
        # Layer 2: Aircraft Blip (Symbol)
        layer_blip = pdk.Layer(
            "ScatterplotLayer",
            data=df,
            get_position='[lon, lat]',
            get_color='[0, 255, 0, 255]', # Bright Green
            get_radius=60, 
            pickable=True,
        )
        
        # Layer 3: Data Block (Text)
        # Offset slightly to the right of the blip
        layer_text = pdk.Layer(
            "TextLayer",
            df,
            pickable=True,
            get_position='[lon, lat]',
            get_text='label',
            get_size=14,
            get_color='[0, 255, 0, 255]',
            get_angle=0,
            # Alignment
            get_text_anchor='"start"',
            get_alignment_baseline='"top"',
            # Offset pixels [x, y]
            get_pixel_offset=[15, -15],
            font_family='"Courier New", monospace',
            font_weight=700
        )
        
        r = pdk.Deck(
            layers=[layer_vector, layer_blip, layer_text],
            initial_view_state=view_state,
            tooltip={"text": "{callsign}\nSpd: {speed}kts\nAlt: {alt}ft"},
            map_style=None # Dark default
        )
        
        st.pydeck_chart(r)
    else:
        st.write("NO RADAR CONTACT")

with col_info:
    st.subheader("STATUS BOARD")
    
    # Runway Status
    if runway_occupied:
        st.markdown('<div class="runway-status-unsafe">RUNWAY 34R: OCCUPIED / UNSAFE</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="runway-status-safe">RUNWAY 34R: CLEAR</div>', unsafe_allow_html=True)
        
    st.write("---")
    st.write("ACTIVE ALERTS")
    if alerts:
        for alert in alerts:
            # New alert box style is 'alert-banner' for critical, or just styled text
            # We'll reuse alert-banner for critical, or a standard amber box for directives
            style_class = "alert-banner" if alert['priority'] == 'CRITICAL' else "metric-box"
            style_extra = "border-color: orange; color: orange;" if alert['priority'] == 'DIRECTIVE' else ""
            
            icao_prio = alert.get('icao_priority', 'N/A')
            st.markdown(f"""
            <div class="{style_class}" style="{style_extra}">
                <b>{alert['recipient']}</b>: {alert['action']}<br>
                Type: {alert['conflict_type']}<br>
                <span style="font-size: 0.8em; color: yellow;">ICAO: {icao_prio}</span>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.success("NO CONFLICTS DETECTED")

    # Aircraft List
    st.write("---")
    st.write("TRAFFIC")
    if display_aircraft:
        for ac in display_aircraft:
            is_alert = any(a['recipient'] == ac['callsign'] for a in alerts)
            # Use metric-box-alert if alert
            box_class = "metric-box-alert" if is_alert else "metric-box"
            
            st.markdown(f"""
            <div class="{box_class}">
                <b>{ac['callsign']}</b><br>
                SPD: {ac['speed']}kts | HDG: {ac['heading']}°<br>
                ALT: {ac['alt']:.0f}ft
            </div>
            """, unsafe_allow_html=True)

# Footer
st.write("---")
sim_time = data.get("simulation_time", 0)
st.caption(f"SIMULATION TIME: T={sim_time}s | UPDATED: {datetime.datetime.now().strftime('%H:%M:%S')} UTC")

# --- Auto-Refresh Logic ---
time.sleep(1) 
st.rerun()
