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
from Datatypes import Position, SensorType, Runway, AlertLevel, WakeTurbulenceCategory  # pyre-ignore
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

def print_cockpit_display(alert, aircraft_name):
    """Simulates an EICAS/ECAM Alert Display"""
    color = Colors.FAIL if alert.priority in ["DIRECTIVE", "CRITICAL"] else Colors.WARNING
    print(f"\n{Colors.BOLD}{'='*40}{Colors.ENDC}")
    print(f"{Colors.BOLD}   ✈️  COCKPIT ALERT SYSTEM ({aircraft_name}) ✈️{Colors.ENDC}")
    print(f"{Colors.BOLD}{'='*40}{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}ALERT:   {alert.conflict_type}{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}PRIORITY:{alert.priority} [{alert.icao_priority}]{Colors.ENDC}")
    print(f"{color}{Colors.BOLD}ACTION:  {alert.action}{Colors.ENDC}")
    print(f"{Colors.CYAN}TARGET:  {alert.recipient}{Colors.ENDC}")
    print(f"RUNWAY:  {alert.runway}")
    print(f"{Colors.BOLD}{'='*40}{Colors.ENDC}\n")

def run_simulation():
    print(f"{Colors.HEADER}--- AUSTIN-BERGSTROM REALISTIC SIMULATION (NTSB Timeline) ---{Colors.ENDC}")
    print("Initializing Core System...")
    rips = RIPS()
    
    # Run loop settings
    SIM_STEP = 0.5 
    time_scale = 10.0 
    
    # Setup Austin Runway 18L
    rw18l = Runway(
        id="18L",
        heading=175.0,
        length=2743.0,
        width=45.0,
        threshold=Position(30.1945, -97.6699, 148.0), 
        is_active=True
    )
    rips.add_runway(rw18l)
    rips.update_weather(visibility=0.2, wind_speed=5.0, precipitation=0.0)
    print(f"{Colors.GREEN}✔ System Initialized. Weather: FOG (0.2km visibility).{Colors.ENDC}\n")

    # FDX1432 Init (10 NM out)
    dist_fdx = 18520.0 
    fdx_speed = 140.0 
    fdx_speed_mps = fdx_speed * 0.514444
    
    # SWA708 Init
    swa_state = "HOLDING"
    swa_pos = Position(30.198, -97.6695, 148.0) # Holding short
    swa_speed: float = 0.0
    
    rips.update_surveillance(SensorType.ADS_B, "SWA708", swa_pos, speed=0.0, heading=175.0)
    rips.aircraft["SWA708"].state.wake_category = WakeTurbulenceCategory.MEDIUM
    
    # Simulation Loop
    t = 0.0
    
    while dist_fdx > -1000: # Allow overflight
        # Time Step
        real_sleep = SIM_STEP / time_scale
        time.sleep(real_sleep)
        t += SIM_STEP
        
        # --- Update FDX1432 ---
        if dist_fdx > 0:
            dist_fdx -= fdx_speed_mps * SIM_STEP
        else:
            # Go around / Overflight logic would go here
            # For now continue straight
            dist_fdx -= fdx_speed_mps * SIM_STEP

        # Calculate Lat/Lon (Heading 175 -> Reciprocal 355)
        # 1 deg lat = 111132m
        lat_offset = (dist_fdx * math.cos(math.radians(355))) / 111132.0
        lon_offset = (dist_fdx * math.sin(math.radians(355))) / (111132.0 * math.cos(math.radians(30.1945)))
        
        # 3 deg glide
        fdx_alt_agl = (dist_fdx / 1852.0) * 318.0 if dist_fdx > 0 else 200.0 # Maintain 200ft if go around
        fdx_pos = Position(30.1945 + lat_offset, -97.6699 + lon_offset, (148.0 + fdx_alt_agl) * 0.3048)
        
        rips.update_surveillance(SensorType.ADS_B, "FDX1432", fdx_pos, speed=fdx_speed, heading=175.0)
        rips.aircraft["FDX1432"].state.wake_category = WakeTurbulenceCategory.HEAVY

        # --- Event Triggers (SWA708) ---
        dist_nm = dist_fdx / 1852.0
        
        # 1. SWA Enters Runway at FDX 2.35 NM
        if 2.30 < dist_nm < 2.40 and swa_state == "HOLDING":
            swa_state = "ENTERING"
            print(f"\n{Colors.WARNING}[T={t:.1f}s] FDX 2.35NM Out. SWA708 Entering Runway...{Colors.ENDC}")
            time_scale = 2.0 # Slow down
            
        # 2. SWA Takeoff Roll at FDX 0.67 NM
        if 0.60 < dist_nm < 0.70 and swa_state == "LINED_UP":
             swa_state = "ROLLING"
             print(f"\n{Colors.FAIL}[T={t:.1f}s] FDX 0.7NM Out. SWA708 Starting Takeoff Roll!{Colors.ENDC}")
             time_scale = 1.0 # Real time

        # SWA Movement Logic
        if swa_state == "ENTERING":
            # Taking position
            # Simply place on runway threshold after 10s
             swa_pos = Position(30.1945, -97.6699, 148.0 * 0.3048) # Threshold
             if dist_nm < 2.0: swa_state = "LINED_UP"
             
        elif swa_state == "LINED_UP":
             swa_pos = Position(30.1945, -97.6699, 148.0 * 0.3048)
             swa_speed = 0.0
             
        elif swa_state == "ROLLING":
             # Accelerate
             swa_speed += 2.0 * SIM_STEP # kts  # pyre-ignore
             dist_rolled = 0.5 * (swa_speed * 0.514444) * (t - 60) # Rough approx
             # Move South (175 deg)
             roll_dist_m = (swa_speed * 0.514444) * SIM_STEP
             # Update pos... for simplicity let's just keep updating status
             
        rips.update_surveillance(SensorType.ADS_B, "SWA708", swa_pos, speed=swa_speed, heading=175.0)

        # --- Detection ---
        rips.detect_conflicts()
        update_dashboard_json(rips, simulation_time=t)
        
        # --- Console ---
        if int(t) % 10 == 0 and abs(t - int(t)) < SIM_STEP:
             print(f"[T={t:.0f}s] FDX: {dist_nm:.1f} NM | SWA State: {swa_state}")
             
        if rips.alerts:
             print_cockpit_display(rips.alerts[-1], "FDX1432")

    print(f"\n{Colors.HEADER}--- SIMULATION COMPLETE ---{Colors.ENDC}")

if __name__ == "__main__":
    import math
    run_simulation()
