import time
from RIPS_core import RIPS
from Datatypes import Position, SensorType

def test_fusion():
    print("Initializing RIPS with Fusion Engine...")
    rips = RIPS()
    
    # 1. Simulate Radar Update (Noisy)
    print("\n--- Test 1: Radar Input ---")
    rips.update_surveillance(
        sensor_type=SensorType.RADAR,
        callsign="TEST_FUSION",
        position=Position(28.5560, 77.1000, 1000.0), # Slightly off
        speed=150.0,
        heading=90.0
    )
    
    ac = rips.aircraft.get("TEST_FUSION")
    print(f"State after Radar: Lat={ac.state.position.latitude:.5f}, Sources={ac.state.source_sensors}")

    # 2. Simulate ADS-B Update (Precise)
    print("\n--- Test 2: ADS-B Input (Fusion) ---")
    rips.update_surveillance(
        sensor_type=SensorType.ADS_B,
        callsign="TEST_FUSION",
        position=Position(28.5562, 77.1002, 1005.0), # More precise
        speed=152.0,
        heading=90.0
    )
    
    ac = rips.aircraft.get("TEST_FUSION")
    print(f"State after ADS-B: Lat={ac.state.position.latitude:.5f}, Sources={ac.state.source_sensors}")
    
    # Check if fusion favored ADS-B (Lat should be closer to 28.5562 than 28.5560)
    # ADS-B weight is higher, so result should be > 28.5561
    if ac.state.position.latitude > 28.5561:
        print("✅ Fusion correctly weighted ADS-B higher than Radar.")
    else:
        print("❌ Fusion failed to weight ADS-B higher.")

    # 3. Simulate Spoofing (ADS-B far from Radar)
    print("\n--- Test 3: Spoofing Detection ---")
    rips.update_surveillance(
        sensor_type=SensorType.RADAR,
        callsign="SPOOF_TARGET",
        position=Position(28.0000, 77.0000, 5000.0),
        speed=200.0
    )
    
    # ADS-B reports position 10km away
    rips.update_surveillance(
        sensor_type=SensorType.ADS_B,
        callsign="SPOOF_TARGET",
        position=Position(28.1000, 77.1000, 5000.0),
        speed=200.0
    )
    
    ac_spoof = rips.aircraft.get("SPOOF_TARGET")
    # Access the internal track to check spoofing flag (since RIPS wrapper might hide it)
    track = rips.fusion_engine.tracks["SPOOF_TARGET"]
    
    if track.is_spoofed:
        print(f"✅ Spoofing Detected! Confidence: {track.spoofing_confidence}")
    else:
        print("❌ Spoofing NOT detected.")

if __name__ == "__main__":
    test_fusion()
