import unittest
from utils_icao_compliance import validate_alert_integrity
from Datatypes import Alert, AlertLevel

class TestICAOCompliance(unittest.TestCase):
    
    def test_compliant_alert(self):
        """Test that a perfectly formed ICAO-compliant alert passes validation."""
        alert = Alert(
            id="test-123",
            conflict_id="conf-001",
            priority="DIRECTIVE", # Internal priority
            icao_priority="EMERG", # Correct mapping
            conflict_type="RUNWAY_OCCUPIED",
            action="GO_AROUND", # Standard phraseology
            recipient="UAL123"
        )
        self.assertTrue(validate_alert_integrity(alert), "Compliant alert should pass")

    def test_non_compliant_phraseology(self):
        """Test that non-standard action phrases fail validation."""
        alert = Alert(
            id="test-124", 
            priority="DIRECTIVE",
            icao_priority="EMERG",
            action="PULL_UP_NOW", # Non-standard
            recipient="UAL123"
        )
        self.assertFalse(validate_alert_integrity(alert), "Non-standard phraseology should fail")

    def test_non_compliant_priority(self):
        """Test that invalid ICAO priority levels fail validation."""
        alert = Alert(
            id="test-125",
            priority="CAUTION",
            icao_priority="LOW_RISK", # Invalid ICAO term
            action="MONITOR",
            recipient="UAL123"
        )
        self.assertFalse(validate_alert_integrity(alert), "Invalid priority should fail")

if __name__ == '__main__':
    unittest.main()
