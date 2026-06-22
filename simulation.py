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
from Datatypes import Position, SensorType, Runway, AlertLevel  # pyre-ignore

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
    print(f"{color}{Colors.BOLD}ACTION:  {alert.action}{Colors.ENDC}")
    print(f"{Colors.CYAN}TARGET:  {alert.recipient}{Colors.ENDC}")
    print(f"RUNWAY:  {alert.runway}")
    print(f"{Colors.BOLD}{'='*40}{Colors.ENDC}\n")

def run_simulation():
    print(f"{Colors.HEADER}--- ARIPAS SYSTEM SIMULATION STARTING ---{Colors.ENDC}")
    print("Initializing Core System...")
    rips = RIPS()
    
    # Setup Runway 09
    rw09 = Runway(
        id="09",
        heading=90.0,
        length=3000.0,
        width=45.0,
        threshold=Position(28.5562, 77.1000, 220.0),
        is_active=True
    )
    rips.add_runway(rw09)
    print(f"{Colors.GREEN}✔ System Initialized. Runway 09 Active.{Colors.ENDC}\n")

    # Simulation Loop
    # Scenario: AI101 (Arrival) vs 6E234 (Departure)
    
    # T=0: Initial State
    print(f"{Colors.BLUE}[T=00s] Traffic Update:{Colors.ENDC}")
    print("  - AI101 (A320): 5NM Final, 160kts")
    print("  - 6E234 (B737): Holding Short Runway 09")
    
    rips.update_surveillance(
        SensorType.RADAR, "AI101", 
        Position(28.5562, 77.0000, 1500.0), # ~5NM out
        speed=160.0, heading=90.0
    )
    rips.detect_conflicts()
    time.sleep(1)

    # T=10: Departure Enters Runway (Unsafe Action)
    print(f"\n{Colors.BLUE}[T=10s] Traffic Update:{Colors.ENDC}")
    print(f"{Colors.WARNING}  ⚠ 6E234 Entering Runway 09 for Takeoff...{Colors.ENDC}")
    
    rips.update_surveillance(
        SensorType.ADS_B, "6E234", 
        Position(28.5562, 77.1050, 220.0), # On Runway Threshold
        speed=15.0, heading=90.0
    )
    # AI101 continues approach
    rips.update_surveillance(
        SensorType.RADAR, "AI101", 
        Position(28.5562, 77.0200, 1200.0), # ~4NM out
        speed=160.0, heading=90.0
    )
    
    rips.detect_conflicts()
    if not rips.alerts:
        print("  System Status: Monitoring... (Separation Adequate)")
    time.sleep(1)

    # T=20: Conflict Developing
    print(f"\n{Colors.BLUE}[T=20s] Traffic Update:{Colors.ENDC}")
    print("  - AI101: 2NM Final (Approaching Decision Height)")
    print("  - 6E234: Lining up (Slow movement)")
    
    # Departure still on runway
    rips.update_surveillance(
        SensorType.ADS_B, "6E234", 
        Position(28.5562, 77.1100, 220.0), 
        speed=20.0, heading=90.0
    )
    # Arrival gets closer -> TTR decreases significantly
    # Position ~1.2NM from threshold (Threshold is 77.1000)
    # 77.1000 - 77.0750 = 0.025 deg ~= 1.5NM
    rips.update_surveillance(
        SensorType.RADAR, "AI101", 
        Position(28.5562, 77.0750, 600.0), 
        speed=150.0, heading=90.0
    )
    
    rips.detect_conflicts()
    
    # Check for alerts
    new_alerts = [a for a in rips.alerts if a.id not in [x.id for x in rips.acars_sent[:-len(rips.alerts)]]] # Simplified check
    
    # In this simulation, we just check the latest alerts
    if rips.alerts:
        last_alert = rips.alerts[-1]
        print_cockpit_display(last_alert)
    else:
        print("  System Status: Monitoring...")

    print(f"\n{Colors.HEADER}--- SIMULATION COMPLETE ---{Colors.ENDC}")

if __name__ == "__main__":
    run_simulation()
