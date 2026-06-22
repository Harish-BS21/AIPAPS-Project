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
import math
from RIPS_core import RIPS  # pyre-ignore
from Datatypes import Position, SensorType, Runway, AlertLevel  # pyre-ignore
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

def print_cockpit_display(alert, current_time, indigo_alt):
    """Simulates an EICAS/ECAM Alert Display"""
    color = Colors.FAIL if alert.priority in ["DIRECTIVE", "CRITICAL"] else Colors.WARNING
    print(f"\n{Colors.BOLD}{'='*40}{Colors.ENDC}")
    print(f"{Colors.BOLD}   ✈️  COCKPIT ALERT SYSTEM  ✈️   [T={current_time}s | 6E-5053 Alt: {indigo_alt:.1f}ft]{Colors.ENDC}")
    print(f"{Colors.BOLD}{'='*40}{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}ALERT:   {alert.conflict_type}{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}PRIORITY:{alert.priority} [{alert.icao_priority}]{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}ACTION:  {alert.action}{Colors.ENDC}")
    print(f"{Colors.CYAN}TARGET:  {alert.recipient}{Colors.ENDC}")
    print(f"RUNWAY:  {alert.runway}")
    print(f"{Colors.BOLD}{'='*40}{Colors.ENDC}\n")



def run_mumbai_simulation():
    print(f"{Colors.HEADER}--- MUMBAI REALISTIC SIMULATION (AAIB Timeline - Jun 8 2024) ---{Colors.ENDC}")
    print("Initializing Core System with BOM Runway 27 Data...")
    rips = RIPS()
    
    # Run loop settings
    SIM_STEP = 0.5 
    time_scale = 10.0 
    
    # Setup Mumbai Runway 27
    rw27 = Runway(
        id="27",
        heading=270.0,
        length=3660.0,
        width=60.0,
        threshold=Position(19.0887, 72.8688, 10.0),
        is_active=True
    )
    rips.add_runway(rw27)
    print(f"{Colors.GREEN}✔ System Initialized. Runway 27 Active.{Colors.ENDC}\n")

    # Indigo 6053 Init (10 NM out)
    dist_indigo = 18520.0 
    indigo_speed = 140.0 
    indigo_speed_mps = indigo_speed * 0.514444
    
    # Air India 657 Init
    ai_state: str = "HOLDING"
    ai_pos: Position = Position(19.0887, 72.8680, 10.0) # Near threshold
    ai_speed: float = 0.0
    
    rips.update_surveillance(SensorType.ADS_B, "AI-657", ai_pos, speed=0.0, heading=270.0)
    rips.aircraft["AI-657"].state.mass_kg = 60000.0 # A320

    # Simulation Loop
    t = 0.0
    
    while dist_indigo > -500: 
        real_sleep = SIM_STEP / time_scale
        time.sleep(real_sleep)
        t += SIM_STEP
        
        # --- Update Indigo 6053 ---
        dist_indigo -= indigo_speed_mps * SIM_STEP
        
        # Heading 270 (West). 1 deg lat = 111132m, 1 deg lon at 19N is ~105000m
        # Reciprocal is 90 (East)
        lat_offset = 0 # Pure East-West
        lon_offset = (dist_indigo / 105000.0) 
        
        indigo_alt: float = max(10.0, (dist_indigo / 1852.0) * 318.0)
        indigo_pos: Position = Position(19.0887, 72.8688 + lon_offset, indigo_alt * 0.3048)
        
        rips.update_surveillance(SensorType.RADAR, "6E-5053", indigo_pos, speed=indigo_speed, heading=270.0)
        
        # --- Event Triggers (AI-657) ---
        dist_nm = dist_indigo / 1852.0
        
        # AI Lineup when Indigo is ~3NM
        if 2.98 < dist_nm < 3.05 and ai_state == "HOLDING":
            ai_state = "LINING_UP"
            print(f"\n{Colors.WARNING}[T={t:.1f}s] Indigo 3.0NM Out. AI-657 Cleared to Line Up (ATC)...{Colors.ENDC}")
            time_scale = 5.0
            
        # AI Takeoff Roll when Indigo is ~0.85 NM (Exactly 22s before threshold as per AAIB: 00:45:05 UTC)
        if 0.84 < dist_nm <= 0.86 and ai_state == "LINING_UP":
            ai_state = "ROLLING"
            print(f"\n{Colors.FAIL}[00:45:05 UTC] Indigo 0.85NM Out. AI-657 Commencing Takeoff Roll!{Colors.ENDC}")
            time_scale = 1.0 # Real time tension
            
        if -0.015 < dist_nm <= 0.05:
            print(f"\n{Colors.WARNING}[00:45:27 UTC] Indigo 6E-5053 crossing runway threshold. AI-657 is rolling ahead.{Colors.ENDC}")

        if -0.2 < dist_nm <= -0.15: # roughly 9 seconds after threshold crossing at 140kts = 0.17 NM
            sep_m = (ai_pos.longitude - indigo_pos.longitude) * 105000.0 if ai_pos.longitude < indigo_pos.longitude else (indigo_pos.longitude - ai_pos.longitude) * 105000.0 # type: ignore
            print(f"\n{Colors.FAIL}[00:45:36 UTC - CLOSEST PROXIMITY] Separation is {sep_m * 3.28084:.0f} feet! (AAIB reported ~1671 feet){Colors.ENDC}")
            
        # AI Movement
        if ai_state == "LINING_UP":
            ai_pos = Position(19.0887, 72.8688, 10.0) # On numbers (Threshold)
            
        elif ai_state == "ROLLING":
            ai_speed += 2.5 * SIM_STEP # type: ignore
            
            # Update Position Westwards (Heading 270)
            # 1 deg lon at 19N is approx 105000m
            # Moving West -> Decrease Longitude
            dist_moved_this_step = (ai_speed * 0.514444) * SIM_STEP
            
            # Simple Euler integration for position
            current_lat = ai_pos.latitude # type: ignore
            current_lon = ai_pos.longitude # type: ignore
            
            # dLon = dist / (111320 * cos(lat))
            d_lon = dist_moved_this_step / (111132.0 * 0.945) # cos(19) ~ 0.945
            
            new_lon = current_lon - d_lon # Moving West (decreasing Lon)
            ai_pos = Position(current_lat, new_lon, 10.0)

        # --- Detection ---
        rips.detect_conflicts()
        update_dashboard_json(rips, simulation_time=t)
        
        # --- Console ---
        if int(t) % 10 == 0 and abs(t - int(t)) < SIM_STEP:
             print(f"[T={t:.0f}s] Indigo: {dist_nm:.1f} NM | AI State: {ai_state}")
             
        if rips.alerts:
             # Just show the last one
             print_cockpit_display(rips.alerts[-1], t, indigo_alt)

    print(f"\n{Colors.HEADER}--- SIMULATION COMPLETE ---{Colors.ENDC}")

if __name__ == "__main__":
    run_mumbai_simulation()
