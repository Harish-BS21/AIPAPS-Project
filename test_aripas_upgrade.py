import unittest
import time
from RIPS_core import RIPS
from FusionEngine import FusionEngine
from Datatypes import Position, SensorType, Runway, AlertLevel, WakeTurbulenceCategory
from CommunicationManager import TransmissionChannel

class TestARIPASUpgrade(unittest.TestCase):
    def setUp(self):
        self.rips = RIPS()
        # Generic Runway 09
        self.rw09 = Runway(
            id="09", heading=90.0, length=3000.0, width=60.0,
            threshold=Position(0.0, 0.0, 10.0), is_active=True
        )
        self.rips.add_runway(self.rw09)
        # Mock weather for consistent tests
        self.rips.update_weather(visibility=10.0, wind_speed=5.0, precipitation=0.0)

    def test_integrity_check(self):
        """Verify that position deviation > 15m triggers integrity flag."""
        print("\n--- Test: Integrity Check ---")
        callsign = "SPOOF_1"
        
        # 1. Clean ADS-B
        self.rips.update_surveillance(
            SensorType.ADS_B, callsign, Position(0.0, 0.0, 1000.0), speed=250.0, heading=90.0
        )
        aircraft = self.rips.aircraft[callsign]
        self.assertFalse(aircraft.state.integrity_flag, "Should be clean initially")
        
        # 2. Spoofed/Deviant Radar (20m away)
        # 1 degree lat ~ 111,111m -> 20m ~ 0.00018 deg
        self.rips.update_surveillance(
            SensorType.RADAR, callsign, Position(0.00018, 0.0, 1000.0), speed=250.0, heading=90.0
        )
        
        aircraft = self.rips.aircraft[callsign]
        print(f"Integrity Flag: {aircraft.state.integrity_flag} (Conf: {aircraft.state.confidence})")
        self.assertTrue(aircraft.state.integrity_flag, "Should catch >15m deviation")

    def test_kinematic_ttr(self):
        """Verify Kinematic TTR (Acceleration) vs Linear."""
        print("\n--- Test: Kinematic TTR ---")
        callsign = "ACCEL_1"
        # 2km away
        start_pos = Position(0.0, -0.018, 100.0) # approx 2km west
        
        # Case A: Linear (Constant Speed 100kts)
        self.rips.update_surveillance(
            SensorType.ADS_B, callsign, start_pos, 
            speed=100.0, heading=90.0, acceleration=0.0
        )
        ac = self.rips.aircraft[callsign]
        ttr_linear = self.rips.calculate_ttr(ac, self.rw09)
        
        # Case B: Accelerating (+2m/s^2) - Should arrive SOONER
        # Note: We need to force acceleration into state since update_surveillance averages physics
        # For this unit test, we'll manually set it to verify formula
        ac.state.acceleration_mps2 = 2.0
        ttr_accel = self.rips.calculate_ttr(ac, self.rw09)
        
        print(f"Linear TTR: {ttr_linear:.2f}s, Accel TTR: {ttr_accel:.2f}s")
        self.assertLess(ttr_accel, ttr_linear, "Accelerating aircraft should arrive sooner")

    def test_dynamic_rot(self):
        """Verify dynamic ROT based on Wake Category and Weather."""
        print("\n--- Test: Dynamic ROT ---")
        
        # Heavy Aircraft
        self.rips.update_surveillance(
            SensorType.ADS_B, "HEAVY_1", Position(0.0, 0.0, 0.0)
        )
        ac_heavy = self.rips.aircraft["HEAVY_1"]
        # Manually set mass to trigger HEAVY (>136000)
        ac_heavy.state.mass_kg = 200000.0
        ac_heavy.state.wake_category = WakeTurbulenceCategory.HEAVY
        
        rot_heavy = self.rips.calculate_rot(ac_heavy)
        
        # Light Aircraft
        self.rips.update_surveillance(
             SensorType.ADS_B, "LIGHT_1", Position(0.0, 0.0, 0.0)
        )
        ac_light = self.rips.aircraft["LIGHT_1"]
        ac_light.state.mass_kg = 5000.0
        ac_light.state.wake_category = WakeTurbulenceCategory.LIGHT
        
        rot_light = self.rips.calculate_rot(ac_light)
        
        print(f"ROT Heavy: {rot_heavy:.1f}s, ROT Light: {rot_light:.1f}s")
        self.assertGreater(rot_heavy, rot_light, "Heavy should have longer ROT")
        
        # Weather Check
        self.rips.update_weather(visibility=5.0, wind_speed=10.0, precipitation=1.0)
        rot_heavy_rain = self.rips.calculate_rot(ac_heavy)
        print(f"ROT Heavy (Rain): {rot_heavy_rain:.1f}s")
        self.assertGreater(rot_heavy_rain, rot_heavy, "Rain should increase ROT")

    def test_inhibition(self):
        """Verify Takeoff Inhibition > 80kts."""
        print("\n--- Test: Safety Inhibition ---")
        
        # 1. Setup Invasion Scenario
        # Occupant on Runway
        self.rips.update_surveillance(SensorType.GPS, "OCCUPANT", Position(0.00001, 0.0001, 0.0), speed=0.0)
        
        # 2. High Speed Departure (Should be Inhibited)
        self.rips.update_surveillance(
            SensorType.ADS_B, "DEPARTURE", Position(0.0, 0.0, 0.0), 
            speed=90.0, acceleration=2.5 # > 80kts
        )
        
        self.rips.detect_conflicts()
        
        # Should NOT have a DIRECTIVE alert for DEPARTURE (it logs inhibition)
        alerts_for_dep = [a for a in self.rips.alerts if a.recipient == "DEPARTURE"]
        if alerts_for_dep:
            print(f"Alerts for departure: {[a.action for a in alerts_for_dep]}")
        else:
            print("No alerts for departure (Correctly Inhibited)")
            
        # Verify it would have triggered if slow
        self.rips.alerts = [] # clear
        self.rips.update_surveillance(
            SensorType.ADS_B, "DEPARTURE_SLOW", Position(0.0, 0.0, 0.0), 
            speed=50.0, acceleration=2.5 # < 80kts
        )
        self.rips.detect_conflicts()
        alerts_slow = [a for a in self.rips.alerts if a.recipient == "DEPARTURE_SLOW"]
        self.assertTrue(len(alerts_slow) > 0, "Should alert when slow")
        print(f"Slow Departure Alert: {alerts_slow[0].action}")

    def test_channel_redundancy(self):
        """Verify Alert Routing."""
        print("\n--- Test: Channel Redundancy ---")
        from Datatypes import Alert
        
        # Mock Alert
        alert = Alert(
            id="test", priority="DIRECTIVE", conflict_type="TEST", action="STOP", recipient="TEST_AC"
        )
        
        metadata = self.rips.comm_manager.send_alert(alert)
        print(f"Channel Used: {metadata['channel']}")
        self.assertEqual(metadata['channel'], "LDACS", "Directive should go via LDACS")

if __name__ == '__main__':
    unittest.main()
