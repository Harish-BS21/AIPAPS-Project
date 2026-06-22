import unittest
from CommunicationManager import CommunicationManager, TransmissionChannel  # pyre-ignore
from Datatypes import Alert, AlertLevel  # pyre-ignore

class TestCommUpgrade(unittest.TestCase):
    def setUp(self):
        self.comm = CommunicationManager()

    def test_vdl2_removed_vdl4_modes_added(self):
        """Verify VDL Mode 2 is gone and VDL Mode 4 / Mode S are present."""
        print("\n--- Test: Channel Upgrade Verification ---")
        
        # Check Enum members
        channel_names = [c.name for c in TransmissionChannel]
        self.assertNotIn("VDL_MODE_2", channel_names, "VDL Mode 2 should be removed")
        self.assertIn("VDL_MODE_4", channel_names, "VDL Mode 4 should be present")
        self.assertIn("MODE_S", channel_names, "Mode S should be present")
        
        # Check specs
        vdl4_specs = self.comm.channels[TransmissionChannel.VDL_MODE_4]
        self.assertEqual(vdl4_specs['bandwidth'], 19.2)
        self.assertEqual(vdl4_specs['latency'], 1.0)
        
        modes_specs = self.comm.channels[TransmissionChannel.MODE_S]
        self.assertEqual(modes_specs['bandwidth'], 1000)
        self.assertEqual(modes_specs['latency'], 0.5)
        
    def test_channel_selection_logic(self):
        """Verify routing prioritization."""
        print("\n--- Test: Channel Selection Logic ---")
        
        # 1. Critical Alert -> LDACS (Primary)
        alert_crit = Alert(id="1", priority="CRITICAL", conflict_type="TEST", action="TEST", recipient="TEST")
        # Ensure LDACS is available
        self.comm.channels[TransmissionChannel.LDACS]["available"] = True
        md = self.comm.send_alert(alert_crit)
        self.assertEqual(md['channel'], "LDACS")
        
        # 2. Critical Alert -> Mode S (Backup 1)
        self.comm.channels[TransmissionChannel.LDACS]["available"] = False
        md = self.comm.send_alert(alert_crit)
        self.assertEqual(md['channel'], "MODE_S", "Should fallback to Mode S for Critical")
        
        # 3. Critical Alert -> VDL Mode 4 (Backup 2)
        self.comm.channels[TransmissionChannel.MODE_S]["available"] = False
        md = self.comm.send_alert(alert_crit)
        self.assertEqual(md['channel'], "VDL_MODE_4", "Should fallback to VDL Mode 4 for Critical")


        # Reset availability
        self.comm.channels[TransmissionChannel.LDACS]["available"] = True
        self.comm.channels[TransmissionChannel.MODE_S]["available"] = True
        self.comm.channels[TransmissionChannel.VDL_MODE_4]["available"] = True

        # 4. Caution Alert -> VDL Mode 4 (Primary)
        alert_caution = Alert(id="2", priority="CAUTION", conflict_type="TEST", action="TEST", recipient="TEST")
        md = self.comm.send_alert(alert_caution)
        self.assertEqual(md['channel'], "VDL_MODE_4", "Caution should prefer VDL Mode 4")
        
        # 5. Caution Alert -> Mode S (Backup)
        self.comm.channels[TransmissionChannel.VDL_MODE_4]["available"] = False
        md = self.comm.send_alert(alert_caution)
        self.assertEqual(md['channel'], "MODE_S", "Caution should fallback to Mode S")

if __name__ == '__main__':
    unittest.main()
