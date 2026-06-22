import time
from RIPS_core import RIPS
from Datatypes import Position, AircraftState, SensorType, Runway, FlightPlan, OperationType

def test_conflicts():
    print("Initializing RIPS...")
    rips = RIPS()
    
    # Setup Runway 09
    rw09 = Runway(
        id="09",
        heading=90.0,
        length=3000.0,
        width=45.0,
        threshold=Position(28.5562, 77.1000, 220.0), # Threshold
        is_active=True
    )
    rips.add_runway(rw09)
    
    print("\n--- Test 1: Simultaneous Approach (Empty Runway) ---")
    # Aircraft A: 30s from threshold
    rips.update_surveillance(
        SensorType.ADS_B, "AC_A", 
        Position(28.5562, 77.0500, 1000.0), # ~2.6NM West
        speed=150.0, heading=90.0
    )
    # Aircraft B: 40s from threshold
    rips.update_surveillance(
        SensorType.ADS_B, "AC_B", 
        Position(28.5562, 77.0400, 1000.0), # ~3.2NM West
        speed=150.0, heading=90.0
    )
    
    rips.detect_conflicts()
    
    # Check for SIMULTANEOUS_APPROACH alert
    found = False
    for alert in rips.alerts:
        if "SIMULTANEOUS_APPROACH" in alert.conflict_type:
            print(f"✅ Alert Generated: {alert.conflict_type} for {alert.recipient}")
            found = True
            break
    if not found:
        print("❌ Failed to detect Simultaneous Approach.")

    print("\n--- Test 2: Runway Occupied (TTR < ROT + 15) ---")
    # Create fresh instance to avoid Fusion history affecting position
    rips = RIPS()
    rips.add_runway(rw09)
    
    # Put AC_A on the runway (Occupant)
    # Move AC_A to runway center
    rips.update_surveillance(
        SensorType.ADS_B, "AC_A", 
        Position(28.5562, 77.1100, 220.0), # On Runway
        speed=20.0, heading=90.0
    )
    
    # AC_B approaching (TTR should be < 45s)
    # Distance approx 3.5km -> TTR ~45s
    rips.update_surveillance(
        SensorType.ADS_B, "AC_B", 
        Position(28.5562, 77.0650, 1000.0), # Moved closer
        speed=150.0, heading=90.0
    )
    
    rips.detect_conflicts()
    
    found = False
    for alert in rips.alerts:
        if "RUNWAY_OCCUPIED" in alert.conflict_type:
            print(f"✅ Alert Generated: {alert.conflict_type} for {alert.recipient} (Action: {alert.action})")
            found = True
            break
    if not found:
        print("❌ Failed to detect Runway Occupied conflict.")

if __name__ == "__main__":
    test_conflicts()
