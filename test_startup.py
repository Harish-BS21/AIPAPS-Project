import time
from RIPS_core import RIPS
from Datatypes import Position, AircraftState, SensorType

def test_startup():
    print("Initializing RIPS...")
    rips = RIPS()
    
    print("Adding dummy aircraft via update_radar...")
    # This call previously caused a crash due to missing arguments in AircraftState
    rips.update_radar(
        callsign="TEST1234",
        position=Position(latitude=28.5562, longitude=77.1000, altitude=1000.0),
        speed=150.0, # knots
        heading=90.0,
        acceleration=0.0
    )
    
    print("Aircraft added successfully.")
    
    print("Running conflict detection cycle...")
    rips.detect_conflicts()
    print("Conflict detection cycle completed without error.")
    
    # Verify aircraft state
    ac = rips.aircraft.get("TEST1234")
    if ac:
        print(f"Verified Aircraft State: Speed={ac.state.speed_kts}kts, Mass={ac.state.mass_kg}kg")
        if SensorType.RADAR in ac.state.source_sensors:
            print("Sensor fusion source verified: RADAR")
    else:
        print("ERROR: Aircraft not found in registry!")

if __name__ == "__main__":
    try:
        test_startup()
        print("\n✅ TEST PASSED")
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
