import time
import math
import uuid
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from copy import deepcopy

from Datatypes import Position, AircraftState, SensorType, AlertLevel  # pyre-ignore

# Sensor Accuracy Weights (Standard Deviation in meters)
# Lower is better. Based on paper "Performance Specifications"
SENSOR_ACCURACY = {
    SensorType.GPS: 5.0,
    SensorType.MLAT: 7.0,
    SensorType.ADS_B: 10.0, # Without GPS correction
    SensorType.LDACS: 5.0,  # High precision
    SensorType.RADAR: 15.0,
    SensorType.TCAS: 30.0
}

@dataclass
class SensorUpdate:
    """Standardized container for a single sensor report."""
    sensor_type: SensorType
    timestamp: float
    callsign: str
    position: Position
    speed_kts: Optional[float] = None
    heading: Optional[float] = None
    vertical_speed_fpm: Optional[float] = None
    acceleration_mps2: Optional[float] = None
    confidence: float = 1.0

class Track:
    """Represents a single physical aircraft being tracked by the fusion engine."""
    def __init__(self, callsign: str):
        self.callsign = callsign
        self.id = str(uuid.uuid4())
        self.updates: List[SensorUpdate] = []
        self.fused_state: Optional[AircraftState] = None
        self.last_fusion_time = 0.0
        self.active_sensors: Set[SensorType] = set()
        
        # Spoofing detection
        self.is_spoofed = False
        self.spoofing_confidence = 0.0

    def add_update(self, update: SensorUpdate, current_time: Optional[float] = None):
        # Keep only recent updates (last 2 seconds) for real-time fusion
        if current_time is None:
            current_time = time.time()
        self.updates = [u for u in self.updates if current_time - u.timestamp < 2.0]
        self.updates.append(update)
        self.active_sensors.add(update.sensor_type)
        self._validate_integrity()
        self._fuse(current_time=current_time)

    def _fuse(self, current_time: Optional[float] = None):
        """
        Fuses available sensor updates into a single state using Weighted Average.
        In a full implementation, this would be an Extended Kalman Filter (EKF).
        """
        if not self.updates:
            return
        if current_time is None:
            current_time = time.time()

        # 1. Determine weights based on sensor accuracy and recency
        total_weight_lat = 0.0
        total_weight_lon = 0.0
        weighted_lat = 0.0
        weighted_lon = 0.0
        
        # Physics accumulators
        speeds: List[float] = []
        headings: List[float] = []
        v_speeds: List[float] = []
        accels: List[float] = []

        most_recent_ts = 0.0

        for update in self.updates:
            # Weight = 1 / (Variance * Age_Factor)
            # Age factor: older data has less weight
            age = max(0.1, current_time - update.timestamp)
            accuracy = SENSOR_ACCURACY.get(update.sensor_type, 20.0)
            weight = 1.0 / (accuracy * age)

            weighted_lat += update.position.latitude * weight
            weighted_lon += update.position.longitude * weight
            total_weight_lat += weight
            total_weight_lon += weight
            
            if update.timestamp > most_recent_ts:
                most_recent_ts = update.timestamp

            if update.speed_kts is not None: speeds.append(update.speed_kts)  # pyre-ignore
            if update.heading is not None: headings.append(update.heading)  # pyre-ignore
            if update.vertical_speed_fpm is not None: v_speeds.append(update.vertical_speed_fpm)  # pyre-ignore
            if update.acceleration_mps2 is not None: accels.append(update.acceleration_mps2)  # pyre-ignore

        # 2. Calculate Fused Position
        fused_lat = weighted_lat / total_weight_lat
        fused_lon = weighted_lon / total_weight_lon
        
        # Altitude: Trust GPS/ADS-B over Radar for altitude
        # Simple logic: take the most recent altitude from the most accurate available sensor
        best_alt = self.updates[-1].position.altitude 
        for sensor in [SensorType.GPS, SensorType.LDACS, SensorType.ADS_B, SensorType.MLAT]:
            for u in reversed(self.updates):
                if u.sensor_type == sensor:
                    best_alt = u.position.altitude
                    break
            else:
                continue
            break

        # 3. Average Physics (Simple mean for now)
        avg_speed = sum(speeds)/len(speeds) if speeds else 0.0
        avg_heading = sum(headings)/len(headings) if headings else 0.0
        avg_v_speed = sum(v_speeds)/len(v_speeds) if v_speeds else 0.0
        avg_accel = sum(accels)/len(accels) if accels else 0.0

        # 4. Update State
        fused_pos = Position(
            latitude=fused_lat,
            longitude=fused_lon,
            altitude=best_alt,
            timestamp=most_recent_ts,
            accuracy_radius=5.0 # Placeholder for calculated covariance
        )

        self.fused_state = AircraftState(
            position=fused_pos,
            speed_kts=avg_speed,
            heading=avg_heading,
            vertical_speed_fpm=avg_v_speed,
            acceleration_mps2=avg_accel,
            last_update_time=most_recent_ts,
            source_sensors=self.active_sensors.copy(),
            confidence=1.0 if not self.is_spoofed else 0.1,
            integrity_flag=self.is_spoofed
        )

    def _validate_integrity(self):
        """
        Checks for spoofing by comparing LDACS/ADS-B data against Radar.
        Requirement: Deviation > 15m -> Flag as unreliable.
        """
        # Get latest updates for key sensors
        latest_surveillance = {}
        for u in self.updates:
            latest_surveillance[u.sensor_type] = u
            
        radar = latest_surveillance.get(SensorType.RADAR)
        ads_b = latest_surveillance.get(SensorType.ADS_B)
        ldacs = latest_surveillance.get(SensorType.LDACS)
        
        self.is_spoofed = False
        self.spoofing_confidence = 0.0
        
        # Compare ADS-B vs Radar
        if ads_b and radar:
            dist = self._haversine(ads_b.position, radar.position)
            if dist > 15.0: # New strict threshold
                self.is_spoofed = True
                self.spoofing_confidence = 0.9
                # print(f"⚠️ INTEGRITY FAILURE: Call {self.callsign} ADS-B/Radar mismatch {dist:.1f}m")
        
        # Compare LDACS vs Radar
        if ldacs and radar:
            dist = self._haversine(ldacs.position, radar.position)
            if dist > 15.0:
                self.is_spoofed = True
                self.spoofing_confidence = 0.9
                # print(f"⚠️ INTEGRITY FAILURE: Call {self.callsign} LDACS/Radar mismatch {dist:.1f}m")

        # Compare LDACS vs ADS-B (Cross-link check)
        if ldacs and ads_b:
            dist = self._haversine(ldacs.position, ads_b.position)
            if dist > 15.0:
                 self.is_spoofed = True 
                 self.spoofing_confidence = 0.8

    def _haversine(self, pos1: Position, pos2: Position) -> float:
        # Simplified haversine for internal check
        R = 6371000
        phi1 = math.radians(pos1.latitude)
        phi2 = math.radians(pos2.latitude)
        dphi = math.radians(pos2.latitude - pos1.latitude)
        dlam = math.radians(pos2.longitude - pos1.longitude)
        a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2) * math.sin(dlam/2)**2
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        return R * c

class FusionEngine:
    def __init__(self):
        self.tracks: Dict[str, Track] = {}

    def update(self, sensor_type: SensorType, callsign: str, position: Position, **kwargs):
        if callsign not in self.tracks:
            self.tracks[callsign] = Track(callsign)
        
        ts = kwargs.get('timestamp') or time.time()
        
        update = SensorUpdate(
            sensor_type=sensor_type,
            timestamp=ts,
            callsign=callsign,
            position=position,
            speed_kts=kwargs.get('speed'),
            heading=kwargs.get('heading'),
            vertical_speed_fpm=kwargs.get('vertical_speed'),
            acceleration_mps2=kwargs.get('acceleration')
        )
        
        self.tracks[callsign].add_update(update, current_time=ts)

    def get_track(self, callsign: str) -> Optional[AircraftState]:
        if callsign in self.tracks:
            return self.tracks[callsign].fused_state
        return None

    def get_all_tracks(self) -> Dict[str, AircraftState]:
        return {cs: t.fused_state for cs, t in self.tracks.items() if t.fused_state}
