import unittest
import time
from RIPS_core import RIPS
from Datatypes import Position, SensorType, Runway, AlertLevel

class TestComprehensiveScenarios(unittest.TestCase):
    def setUp(self):
        self.rips = RIPS()
        # Generic Runway 09
        self.rw09 = Runway(
            id="09", heading=90.0, length=3000.0, width=60.0,
            threshold=Position(0.0, 0.0, 10.0), is_active=True
        )
        self.rips.add_runway(self.rw09)

    def test_rejected_takeoff_conflict(self):
        """Scenario 1: High-Speed Rejected Takeoff vs Crossing Aircraft"""
        print("\n--- Testing Scenario 1: Rejected Takeoff ---")
        
        # Aircraft A: Taking off (High Speed)
        self.rips.update_surveillance(
            SensorType.ADS_B, "AC_A", Position(0.0, 0.01, 10.0), 
            speed=120.0, heading=90.0
        )
        
        # Aircraft B: Crossing Runway ahead
        self.rips.update_surveillance(
            SensorType.RADAR, "AC_B", Position(0.0, 0.02, 10.0), 
            speed=15.0, heading=180.0
        )
        
        start_time = time.time()
        self.rips.detect_conflicts()
        end_time = time.time()
        
        alerts = self.rips.alerts
        self.assertTrue(len(alerts) > 0, "Should detect conflict")
        print(f"Alert Generated: {alerts[-1].action} for {alerts[-1].recipient}")
        print(f"Detection Time: {(end_time - start_time)*1000:.2f}ms")

    def test_erratic_vehicle(self):
        """Scenario 2: Erratic Vehicle entering runway"""
        print("\n--- Testing Scenario 2: Erratic Vehicle ---")
        
        # Aircraft Landing (Closer to trigger alert)
        self.rips.update_surveillance(
            SensorType.RADAR, "LANDING_1", Position(0.0, -0.01, 200.0), 
            speed=140.0, heading=90.0
        )
        
        # Vehicle entering runway rapidly
        self.rips.update_surveillance(
            SensorType.GPS, "VEHICLE_1", Position(0.0, 0.01, 10.0), 
            speed=45.0, heading=0.0 # Crossing
        )
        
        self.rips.detect_conflicts()
        alerts = self.rips.alerts
        self.assertTrue(len(alerts) > 0, "Should detect vehicle incursion")
        print(f"Alert Generated: {alerts[-1].action} for {alerts[-1].recipient}")

    def test_low_visibility_drift(self):
        """Scenario 3: Low Visibility Drift"""
        print("\n--- Testing Scenario 3: Low Vis Drift ---")
        self.rips.update_weather(visibility=0.2, wind_speed=15.0, precipitation=1.0)
        
        # Aircraft drifting slightly off centerline but still in protected zone
        self.rips.update_surveillance(
            SensorType.RADAR, "DRIFT_1", Position(0.0001, -0.02, 100.0), 
            speed=135.0, heading=92.0 # Drifting
        )
        
        # Obstacle on runway
        self.rips.update_surveillance(
            SensorType.ADS_B, "OBSTACLE", Position(0.0, 0.01, 10.0), 
            speed=0.0, heading=90.0
        )
        
        self.rips.detect_conflicts()
        alerts = self.rips.alerts
        self.assertTrue(len(alerts) > 0, "Should detect conflict despite drift")
        print(f"Alert Generated: {alerts[-1].action}")

    def test_tailgating(self):
        """Scenario 4: Tailgating (Loss of Separation)"""
        print("\n--- Testing Scenario 4: Tailgating ---")
        
        # Leader
        self.rips.update_surveillance(
            SensorType.RADAR, "LEADER", Position(0.0, -0.01, 50.0), 
            speed=130.0, heading=90.0
        )
        
        # Follower (Too close)
        self.rips.update_surveillance(
            SensorType.RADAR, "FOLLOWER", Position(0.0, -0.02, 100.0), 
            speed=140.0, heading=90.0
        )
        
        self.rips.detect_conflicts()
        alerts = self.rips.alerts
        self.assertTrue(len(alerts) > 0, "Should detect simultaneous approach/tailgating")
        print(f"Alert Generated: {alerts[-1].action} for {alerts[-1].recipient}")

if __name__ == '__main__':
    unittest.main()
