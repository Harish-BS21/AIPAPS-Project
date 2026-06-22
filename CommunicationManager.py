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
import random
from typing import Dict, Any, Optional
from enum import Enum, auto
from Datatypes import AlertLevel  # pyre-ignore

class TransmissionChannel(Enum):
    LDACS = auto()
    VDL_MODE_4 = auto()
    MODE_S = auto()
    ACARS = auto()
    SATCOM = auto()

class CommunicationManager:
    def __init__(self):
        self.channels = {
            TransmissionChannel.LDACS: {"bandwidth": 2600, "latency": 0.05, "available": True}, # kbps, seconds
            TransmissionChannel.VDL_MODE_4: {"bandwidth": 19.2, "latency": 1.0, "available": True},
            TransmissionChannel.MODE_S: {"bandwidth": 1000, "latency": 0.5, "available": True}, # 1 Mbps burst
            TransmissionChannel.ACARS: {"bandwidth": 2.4, "latency": 5.0, "available": True},
            TransmissionChannel.SATCOM: {"bandwidth": 432, "latency": 1.5, "available": True}
        }
        self.message_log = []

    def send_alert(self, alert: Any) -> Dict[str, Any]:
        """
        Routes an alert through the appropriate channel based on priority and availability.
        Returns metadata about the transmission.
        """
        priority = AlertLevel[alert.priority]
        channel = self._select_best_channel(priority)
        
        transmission_metadata = self._simulate_transmission(channel, alert)
        self.message_log.append(transmission_metadata)
        
        print(f"📡 [COMM] Sent {alert.conflict_type} via {channel.name} (Latency: {transmission_metadata['latency']:.3f}s)")
        return transmission_metadata

    def _select_best_channel(self, priority: AlertLevel) -> TransmissionChannel:
        """
        Selects channel based on redundancy logic.
        Priority 0/1 (DIRECTIVE/WARNING) -> LDACS
        """
        # 1. Critical/Directive/Warning -> Prefer LDACS, then Mode S (Fast), then VDL 4 (Robust)
        if priority in [AlertLevel.CRITICAL, AlertLevel.DIRECTIVE, AlertLevel.WARNING]:
            if self.channels[TransmissionChannel.LDACS]["available"]:
                return TransmissionChannel.LDACS
            elif self.channels[TransmissionChannel.MODE_S]["available"]:
                return TransmissionChannel.MODE_S
            elif self.channels[TransmissionChannel.VDL_MODE_4]["available"]:
                return TransmissionChannel.VDL_MODE_4
        
        # 2. Caution/Advisory -> Prefer VDL 4, then Mode S
        if self.channels[TransmissionChannel.VDL_MODE_4]["available"]:
            return TransmissionChannel.VDL_MODE_4
        if self.channels[TransmissionChannel.MODE_S]["available"]:
            return TransmissionChannel.MODE_S
        
        # 3. Fallback hierarchy
        if self.channels[TransmissionChannel.SATCOM]["available"]:
            return TransmissionChannel.SATCOM
        return TransmissionChannel.ACARS

    def _simulate_transmission(self, channel: TransmissionChannel, alert: Any) -> Dict[str, Any]:
        """
        Simulates network characteristics.
        """
        specs = self.channels[channel]
        base_latency = float(specs["latency"])
        
        # Add jitter
        jitter = random.uniform(0, base_latency * 0.1)
        total_latency = base_latency + jitter
        
        # LDACS specific check: < 2.0s requirement
        if channel == TransmissionChannel.LDACS:
             # Ensure high performance
             total_latency = min(total_latency, 0.5) 

        return {
            "channel": channel.name,
            "latency": total_latency,
            "timestamp": time.time(),
            "alert_id": alert.id,
            "success": True
        }
