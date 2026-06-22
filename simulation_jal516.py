import sys
# Force UTF-8 encoding for stdout/stderr to prevent CP1252 encoding errors on Windows
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

import time
from RIPS_core import RIPS  # pyre-ignore
from Datatypes import Position, Runway, AlertLevel, AircraftState, SensorType  # pyre-ignore
from utils_dashboard import update_dashboard_json  # pyre-ignore

# ANSI Colors for Console Output
class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

def print_cockpit_display(alert):
    """Simulates an EICAS/ECAM Alert Display"""
    color = Colors.FAIL if alert.priority in ["DIRECTIVE", "CRITICAL"] else Colors.WARNING
    print(f"\n{Colors.BOLD}{'='*40}{Colors.ENDC}")
    print(f"{Colors.BOLD}   ✈️  COCKPIT ALERT SYSTEM  ✈️{Colors.ENDC}")
    print(f"{Colors.BOLD}{'='*40}{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}ALERT:   {alert.conflict_type}{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}PRIORITY:{alert.priority} [{alert.icao_priority}]{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}ACTION:  {alert.action}{Colors.ENDC}")
    print(f"{Colors.CYAN}TARGET:  {alert.recipient}{Colors.ENDC}")
    print(f"RUNWAY:  {alert.runway}")
    print(f"{Colors.BOLD}{'='*40}{Colors.ENDC}\n")

def run_simulation():
    print(f"{Colors.HEADER}--- HANEDA JAL516 vs JA722A REALISTIC SIMULATION (NTSB Timeline) ---{Colors.ENDC}")
    print("Initializing Core System...")
    rips = RIPS()
    
    # Run loop settings
    SIM_STEP = 0.5 # seconds per loop iteration (internal resolution)
    time_scale = 10.0 # Start fast
    
    # Setup Haneda Runway 34R (Heading 337)
    # Threshold: 35.5226, 139.7923
    rw34r = Runway(
        id="34R", 
        heading=337.0, 
        length=3360.0, 
        width=60.0, 
        threshold=Position(35.5226, 139.7923, 10.0), 
        is_active=True
    )
    rips.add_runway(rw34r)
    print(f"{Colors.GREEN}✔ System Initialized. Haneda Runway 34R Active.{Colors.ENDC}\n")

    # JAL516 Init State (10 NM out)
    dist_jal = 18520.0 # 10 NM in meters
    jal_speed = 140.0 # kts
    jal_speed_mps = jal_speed * 0.514444
    
    # JA722A Init State
    ja722a_state = "HOLDING" # HOLDING, ENTERING, ON_RUNWAY
    cg_pos = Position(35.5291, 139.7885, 10.0) # Holding point
    rips.update_surveillance(SensorType.ADS_B, "JA722A", cg_pos, speed=0.0, heading=337.0)
    rips.aircraft["JA722A"].state.mass_kg = 20000.0

    # Simulation Loop
    t = 0.0
    collision_imminent = False
    
    while dist_jal > -100: # Run until past threshold
        # Time Management
        real_sleep = SIM_STEP / time_scale
        time.sleep(real_sleep)
        t += SIM_STEP
        
        # --- Update JAL516 (Approaching) ---
        dist_jal -= jal_speed_mps * SIM_STEP
        
        # Calculate Lat/Lon based on distance from threshold along reciprocal heading (157 deg)
        # Heading 337 -> Reciprocal 157
        # 1 deg lat = 111132m
        lat_offset = (dist_jal * math.cos(math.radians(157))) / 111132.0
        lon_offset = (dist_jal * math.sin(math.radians(157))) / (111132.0 * math.cos(math.radians(35.5226)))
        
        jal_alt = max(10.0, (dist_jal / 1852.0) * 318.0) # 318ft per NM (Standard 3 deg glide)
        
        jal_pos = Position(35.5226 + lat_offset, 139.7923 + lon_offset, jal_alt * 0.3048) # Convert ft to m
        rips.update_surveillance(SensorType.RADAR, "JAL516", jal_pos, speed=jal_speed, heading=337.0)
        rips.aircraft["JAL516"].state.mass_kg = 200000.0 # A350 Heavy

        # --- Event Triggers (JA722A) ---
        # Trigger entry when JAL is ~4800m out (approx 66s from threshold per NTSB)
        if 4700 < dist_jal < 4800 and ja722a_state == "HOLDING":
            ja722a_state = "ENTERING"
            print(f"\n{Colors.WARNING}[T={t:.1f}s] JAL 2.5NM Out. JA722A Entering Runway...{Colors.ENDC}")
            time_scale = 1.0 # Slow down to real time for critical event

        # JA722A Movement Logic
        if ja722a_state == "ENTERING":
            # Move from hold to center (simplified 10s taxi)
            cg_pos = Position(35.52674, 139.79050, 10.0) 
            rips.update_surveillance(SensorType.ADS_B, "JA722A", cg_pos, speed=10.0, heading=270.0)
            # Switch to ON_RUNWAY after few seconds
            if dist_jal < 4000:
                ja722a_state = "ON_RUNWAY"
                print(f"{Colors.FAIL}⚠ JA722A STOPPED ON RUNWAY 34R{Colors.ENDC}")
        
        elif ja722a_state == "ON_RUNWAY":
            cg_pos = Position(35.52674, 139.79014, 10.0) # Centerline
            rips.update_surveillance(SensorType.ADS_B, "JA722A", cg_pos, speed=0.0, heading=337.0)

        # --- Detection & Dashboard ---
        rips.detect_conflicts()
        update_dashboard_json(rips, simulation_time=t)
        
        # --- Console Output ---
        # Print status every 5 seconds (sim time) or if alert changes
        if int(t) % 10 == 0 and abs(t - int(t)) < SIM_STEP:
             dist_nm = dist_jal / 1852.0
             print(f"[T={t:.0f}s] JAL516: {dist_nm:.1f} NM | Speed: {time_scale}x")
             
        if rips.alerts:
             # Check for specific alerts for our scenario participants
             current_ids = [a.id for a in rips.alerts]
             
             # Filter for relevant alerts to show in console
             relevant_alerts = [a for a in rips.alerts if a.recipient in ["JAL516", "JA722A"]]
             
             # Print unique recent alerts (simple dedup by ID or just showing state)
             # For this demo, let's just print the most critical alert for EACH aircraft if it exists
             
             jal_alert = next((a for a in reversed(relevant_alerts) if a.recipient == "JAL516"), None)
             ja722_alert = next((a for a in reversed(relevant_alerts) if a.recipient == "JA722A"), None)
             
             if jal_alert:
                 print_cockpit_display(jal_alert)
             if ja722_alert and (not jal_alert or ja722_alert.id != jal_alert.id):
                 print_cockpit_display(ja722_alert)
             
        # Stop near 0
        if dist_jal < 50:
            print(f"\n{Colors.FAIL}!!! IMPACT POINT REACHED !!!{Colors.ENDC}")
            break

    time.sleep(2)
    print(f"\n{Colors.HEADER}--- SIMULATION COMPLETE ---{Colors.ENDC}")

if __name__ == "__main__":
    import math # Ensure math is available
    run_simulation()
