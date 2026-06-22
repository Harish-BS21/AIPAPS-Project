import time
import sys
from XPlaneConnector import XPlaneConnector  # pyre-ignore
from RIPS_core import RIPS  # pyre-ignore
from Datatypes import Position, SensorType, Runway, OperationType, FlightPlan, Aircraft  # pyre-ignore

# Helper for console output
class Colors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

def setup_demo_scenario(rips):
    """
    Sets up a static scenario to test against the player.
    We'll assume the player is landing at Haneda (RJTT) Runway 34R.
    We will place an 'Intruder' aircraft on the runway.
    """
    # Haneda Runway 34R
    rw34r = Runway(
        id="34R", 
        heading=337.0, 
        length=3360.0, 
        width=60.0, 
        threshold=Position(35.5226, 139.7923, 10.0), 
        is_active=True
    )
    rips.add_runway(rw34r)
    
    # Intruder (Static on Runway)
    # Positioned ~1000m down the runway
    intruder_pos = Position(35.531, 139.787, 10.0)
    rips.update_surveillance(SensorType.ADS_B, "INTRUDER", intruder_pos, speed=0.0, heading=337.0)
    
    print(f"{Colors.OKGREEN}Scenario Loaded: Haneda Runway 34R + Static Intruder{Colors.ENDC}")

def run_integration():
    print(f"{Colors.HEADER}--- ARIPAS <-> X-PLANE INTEGRATION ---{Colors.ENDC}")
    
    # 1. Init ARIPAS
    rips = RIPS()
    setup_demo_scenario(rips)
    
    # 2. Init X-Plane
    connector = XPlaneConnector()
    connector.start()
    
    print("Waiting for X-Plane connection...")
    
    try:
        while True:
            # Fetch Player State
            ownship_state = connector.get_ownship_state()
            
            if ownship_state:
                # Update ARIPAS with Player Data
                rips.update_surveillance(
                    SensorType.RADAR, # Treat ownship as Radar track for now
                    "PLAYER",
                    ownship_state.position,
                    speed=ownship_state.speed_kts,
                    heading=ownship_state.heading
                )
                
                # Run Logic
                rips.detect_conflicts()
                
                # Output Status
                sys.stdout.write(f"\rPLAYER: {ownship_state.speed_kts:.0f}kts, Alt: {ownship_state.position.altitude:.0f}m | Alerts: {len(rips.alerts)}   ")
                sys.stdout.flush()
                
                if rips.alerts:
                    for alert in rips.alerts:
                        # Only show critical alerts to avoid spam
                        if alert.priority in ["CRITICAL", "DIRECTIVE"]:
                             msg = f"AIPAPS ALERT: {alert.action}!"
                             print(f"\n{Colors.FAIL}!!! {alert.conflict_type} - {alert.action} !!!{Colors.ENDC}")
                             # Send to X-Plane HUD
                             # Position 20, 20 is usually bottom left. Let's try to center-ish (depends on resolution).
                             # Safe bet: 50, 600 or just use default (-1) which might not display well.
                             # Let's try 300, 700 (Often top left-center). 
                             connector.send_text(msg, 300, 700)
            else:
                sys.stdout.write("\rWaiting for data... (Ensure X-Plane Data Output 3, 17, 20 are checked)")
                sys.stdout.flush()
                
            time.sleep(0.1)
            
    except KeyboardInterrupt:
        print("\nStopping...")
        connector.stop()

if __name__ == "__main__":
    run_integration()
