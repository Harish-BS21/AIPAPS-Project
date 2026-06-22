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
import json
import math
import numpy as np  # pyre-ignore
from scipy.spatial import KDTree  # pyre-ignore
import networkx as nx  # pyre-ignore
import threading
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple, Set, Any, cast
import logging
import random
from copy import deepcopy
import uuid

# Configure logging
logging.basicConfig(
    filename="acars_alerts.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

from Datatypes import (  # pyre-ignore
    Position, AircraftState, Runway, Taxiway, FlightPlan,
    RunwayConflictWarning, Aircraft, Alert, SensorType, AlertLevel, WakeTurbulenceCategory
)
from Constants import (  # pyre-ignore
    ICAO_ALERT_PRIORITIES, ICAO_CONFLICT_TYPES, ICAO_ACTIONS, TAXI_LOOKAHEAD_SECONDS, MIN_TAXI_LOOKAHEAD_DISTANCE,
    MAX_TAXI_TURN_RATE_DPS, TAXI_WAYPOINT_PROXIMITY, WARNING_TIME_HORIZON,
    RUNWAY_CROSSING_WINDOW_SECONDS, METERS_PER_DEGREE_LAT, EARTH_RADIUS_METERS, UPDATE_INTERVAL, MIN_ALERT_TIME,
    WarningPriority, ConflictType, OperationType
)
from Spatial_indexing import SpatialIndex  # pyre-ignore
from FusionEngine import FusionEngine  # pyre-ignore
from CommunicationManager import CommunicationManager  # pyre-ignore
from utils_icao_compliance import validate_alert_integrity  # pyre-ignore

class RIPS:
    def __init__(self):
        self.acars_sent = []
        self.acars_alerts = []
        self.aircraft: Dict[str, Aircraft] = {}
        self.runways: Dict[str, Runway] = {}
        self.vehicles: Dict[str, Dict] = {}
        self.alerts: List[Alert] = []
        self.weather: Dict = {"visibility": 10.0, "wind_speed": 5.0, "precipitation": 0.0}
        self.flight_plans: Dict[str, FlightPlan] = {}
        self.taxiways: Dict[str, Taxiway] = {}
        self.lock = threading.RLock()
        self.active_alerts: Dict[str, Alert] = {}
        self.last_alert_time: Dict[str, float] = {}
        self.taxi_graph = nx.Graph()
        self.node_positions: List[Tuple[float, float]] = []
        self.node_ids: List[str] = []
        self.node_id_to_pos_obj: Dict[str, Position] = {}
        self.kd_tree = None
        self.spatial_index = SpatialIndex()
        self.active_warnings: Dict[str, RunwayConflictWarning] = {}
        
        # Initialize Fusion Engine
        self.fusion_engine = FusionEngine()
        self.comm_manager = CommunicationManager()
        
        # Updated thresholds using new AlertLevel enum
        self.warning_thresholds = {
            AlertLevel.CAUTION: 90,
            AlertLevel.WARNING: 60,
            AlertLevel.DIRECTIVE: 30
        }
        self.input_handlers = []

    def start(self):
        for handler in self.input_handlers:
            handler.start()

    def stop(self):
        for handler in self.input_handlers:
            handler.stop()

    def add_aircraft(self, aircraft: Aircraft):
        with self.lock:
            self.aircraft[aircraft.callsign] = aircraft
            self.spatial_index.update_position(aircraft.callsign, aircraft.state.position)

    def add_runway(self, runway: Runway):
        with self.lock:
            self.runways[runway.id] = runway
            if not runway.polygon:
                runway.polygon = self._create_runway_polygon(runway)

    def add_taxiway(self, taxiway: Taxiway):
        with self.lock:
            self.taxiways[taxiway.id] = taxiway
            for i, node_pos_obj in enumerate(taxiway.nodes):
                node_id = f"{taxiway.id}_{i}"
                if node_id not in self.taxi_graph:
                    self.taxi_graph.add_node(node_id, pos=(node_pos_obj.latitude, node_pos_obj.longitude))
                    self.node_positions.append((node_pos_obj.latitude, node_pos_obj.longitude))
                    self.node_ids.append(node_id)
                    self.node_id_to_pos_obj[node_id] = node_pos_obj
            for i in range(len(taxiway.nodes) - 1):
                node1_id, node2_id = f"{taxiway.id}_{i}", f"{taxiway.id}_{i+1}"
                pos1, pos2 = taxiway.nodes[i], taxiway.nodes[i+1]
                dist = self._haversine(pos1, pos2)
                self.taxi_graph.add_edge(node1_id, node2_id, weight=dist)
            if self.node_positions:
                self.kd_tree = KDTree(np.array(self.node_positions))

    def update_surveillance(self, sensor_type: SensorType, callsign: str, position: Position,
                           speed: float = 0.0, heading: float = 0.0, 
                           vertical_speed: float = 0.0, acceleration: float = 0.0,
                           timestamp: Optional[float] = None):
        """
        Generic entry point for all surveillance data (Radar, ADS-B, MLAT).
        Delegates to FusionEngine for state estimation.
        """
        # 1. Feed data to Fusion Engine
        self.fusion_engine.update(
            sensor_type=sensor_type,
            callsign=callsign,
            position=position,
            speed=speed,
            heading=heading,
            vertical_speed=vertical_speed,
            acceleration=acceleration,
            timestamp=timestamp
        )
        
        # 2. Retrieve Fused State
        fused_state = self.fusion_engine.get_track(callsign)
        if not fused_state:
            return

        with self.lock:
            if callsign in self.aircraft:
                # Update existing aircraft with fused state
                self.aircraft[callsign].state = fused_state
                self.spatial_index.update_position(callsign, fused_state.position)
            else:
                # Create new aircraft
                # Auto-assign Wake Category if not present
                fused_state.wake_category = self._get_wake_category(fused_state.mass_kg)
                
                ac = Aircraft(
                    callsign=callsign,
                    state=fused_state
                )
                self.add_aircraft(ac)

    def _get_wake_category(self, mass_kg: float) -> WakeTurbulenceCategory:
        if mass_kg > 136000:
            return WakeTurbulenceCategory.HEAVY
        elif mass_kg > 7000:
            return WakeTurbulenceCategory.MEDIUM
        return WakeTurbulenceCategory.LIGHT
    
    # Legacy wrapper for backward compatibility with existing test scripts
    def update_radar(self, callsign: str, position: Position,
                    speed: float, heading: float, acceleration: float):
        self.update_surveillance(
            SensorType.RADAR, callsign, position, 
            speed=speed, heading=heading, acceleration=acceleration
        )

    def update_flight_plan(self, flight_plan: FlightPlan):
        with self.lock:
            self.flight_plans[flight_plan.flight_number] = flight_plan
            if flight_plan.flight_number in self.aircraft:
                self.aircraft[flight_plan.flight_number].flight_plan = flight_plan
                if flight_plan.taxi_path:
                    self._calculate_taxi_path(flight_plan.flight_number)

    def update_weather(self, visibility: float, wind_speed: float, precipitation: float):
        with self.lock:
            self.weather = {"visibility": visibility, "wind_speed": wind_speed, "precipitation": precipitation}

    # --- Advanced Conflict Detection Logic (Phase 3) ---

    def calculate_ttr(self, aircraft: Aircraft, runway: Runway) -> float:
        """
        Calculates Time-To-Runway (TTR) using 2nd Order Kinematic Formula.
        d = v*t + 0.5*a*t^2  => 0.5*a*t^2 + v*t - d = 0
        """
        dist = self._haversine(aircraft.state.position, runway.threshold)
        speed_mps = aircraft.state.speed_kts * 0.514444
        accel_mps2 = aircraft.state.acceleration_mps2
        
        if speed_mps < 1.0 and abs(accel_mps2) < 0.1: return 9999.0 # Stopped

        # If accel is negligible, use linear: t = d/v
        if abs(accel_mps2) < 0.05:
            return dist / speed_mps if speed_mps > 0 else 9999.0
            
        # Quadratic formula: t = (-v + sqrt(v^2 - 4(0.5a)(-d))) / 2(0.5a)
        # t = (-v + sqrt(v^2 + 2ad)) / a
        discriminant = speed_mps**2 + 2 * accel_mps2 * dist
        
        if discriminant < 0:
            # Will never reach with current deceleration
            return 9999.0
            
        sqrt_disc = math.sqrt(discriminant)
        t1 = (-speed_mps + sqrt_disc) / accel_mps2
        t2 = (-speed_mps - sqrt_disc) / accel_mps2
        
        # Return smallest positive time
        times = [t for t in [t1, t2] if t > 0]
        return min(times) if times else 9999.0

    def calculate_rot(self, aircraft: Aircraft) -> float:
        """
        Calculates Runway Occupancy Time (ROT) = D_roll / AS_avg
        """
        # 1. Determine D_roll based on Wake Category (ICAO-based estimates)
        # Heavy: ~2500m, Medium: ~1500m, Light: ~1000m
        d_roll_map = {
            WakeTurbulenceCategory.HEAVY: 2500.0,
            WakeTurbulenceCategory.MEDIUM: 1500.0,
            WakeTurbulenceCategory.LIGHT: 1000.0
        }
        category = getattr(aircraft.state, 'wake_category', WakeTurbulenceCategory.MEDIUM) or WakeTurbulenceCategory.MEDIUM
        d_roll = d_roll_map.get(category, 1500.0)
        
        # 2. Average Speed (AS_avg)
        # Assume landing speed ~140kts (72m/s) to exit speed ~30kts (15m/s) -> Avg ~ 43 m/s
        # Or use current speed if on roll
        as_avg = 43.0 
        
        rot = d_roll / as_avg
        
        # 3. Weather Multiplier (Precipitation/Low Friction)
        if self.weather.get("precipitation", 0) > 0:
            rot *= 1.2
            
        return rot

    def _is_approaching(self, aircraft: Aircraft, runway: Runway) -> bool:
        """Checks if aircraft is approaching the runway (within 10NM and aligned)."""
        dist = self._haversine(aircraft.state.position, runway.threshold)
        if dist > 18520: # > 10 NM
            return False
        
        # Check alignment (simplified: heading within 30 degrees of runway heading)
        heading_diff = abs(aircraft.state.heading - runway.heading)
        if heading_diff > 180: heading_diff = 360 - heading_diff
        
        # Exclude aircraft on ground (Alt < 100ft and Speed < 60kts)
        if aircraft.state.position.altitude < 30.48 and aircraft.state.speed_kts < 60:
            return False

        return heading_diff < 30.0

    def detect_conflicts(self, timestamp: Optional[float] = None):
        """
        Main conflict detection loop.
        Implements ARIPAS logic: TTR - ROT <= Safety_Margin
        """
        with self.lock:
            current_time = timestamp if timestamp is not None else time.time()
            self._clean_stale_alerts(current_time)

            if not hasattr(self, 'runway_entry_times'):
                self.runway_entry_times = {}

            all_on_runway = set()

            for runway_id, runway in self.runways.items():
                if not runway.is_active:
                    continue
                
                # 1. Categorize Aircraft
                approaching_aircraft = []  # pyre-ignore
                on_runway_aircraft = []  # pyre-ignore
                
                # Check Aircraft
                for callsign, ac in self.aircraft.items():
                    is_on = self._point_in_runway_polygon((ac.state.position.latitude, ac.state.position.longitude), runway)
                    is_app = self._is_approaching(ac, runway)
                    
                    if is_on:
                        on_runway_aircraft.append(ac)
                        all_on_runway.add(callsign)
                        if callsign not in self.runway_entry_times:
                            self.runway_entry_times[callsign] = current_time
                    elif is_app:
                        approaching_aircraft.append(ac)

                # Check Vehicles (Treat as Obstacles/Aircraft for conflict logic)
                for v_id, v_data in self.vehicles.items():
                    pos = v_data.get("position")
                    if pos and self._point_in_runway_polygon((pos.latitude, pos.longitude), runway):
                        # Create dummy aircraft object for vehicle
                        v_state = AircraftState(
                            position=pos,
                            speed_kts=v_data.get("speed", 0),
                            heading=v_data.get("heading", 0)
                        )
                        v_obj = Aircraft(callsign=v_id, state=v_state)
                        on_runway_aircraft.append(v_obj)
                        all_on_runway.add(v_id)
                        if v_id not in self.runway_entry_times:
                            self.runway_entry_times[v_id] = current_time

                occupant = on_runway_aircraft[0] if on_runway_aircraft else None
                
                # 2. Check Conflicts
                for ac in approaching_aircraft:
                    ttr = self.calculate_ttr(ac, runway)
                    
                    # Scenario A: Runway Occupied
                    if occupant:
                        # Calculate ROT remaining dynamically
                        total_rot = self.calculate_rot(occupant)
                        entry_time = self.runway_entry_times.get(occupant.callsign, current_time)
                        elapsed = current_time - entry_time
                        rot_remaining = max(5.0, total_rot - elapsed)
                        
                        # Paper Formula: TTR - ROT <= 15s
                        margin = ttr - rot_remaining
                        
                        # Decision Height Guard: Alert if < 500ft (152.4m) and runway occupied
                        is_below_dh = ac.state.position.altitude < 152.4
                        
                        if margin <= 15.0 or is_below_dh:
                            priority = AlertLevel.DIRECTIVE if (margin < 5.0 or is_below_dh) else AlertLevel.WARNING
                            
                            # SAFETY CONTROLS (INHIBITION)
                            # 1. Takeoff Inhibition: No DIRECTIVE if Speed > 80kts (V1 regime) AND On Ground
                            is_on_ground = ac.state.position.altitude < 15.24 # 50ft
                            is_dep = False
                            if ac.flight_plan:
                                is_dep = (ac.flight_plan.operation == OperationType.DEPARTURE)
                            else:
                                is_dep = is_on_ground and ac.state.speed_kts > 80.0 and ac.state.acceleration_mps2 >= -0.5

                            if priority == AlertLevel.DIRECTIVE and ac.state.speed_kts > 80.0 and is_on_ground and is_dep:
                                # Downgrade to LOG/Advisory-only effectively suppressing it for pilot
                                print(f"🚫 [INHIBIT] Takeoff Inhibition active for {ac.callsign} (>80kts)")
                                continue

                            # 2. Landing Inhibition: No CAUTION if < 50ft AGL
                            # Note: Logic here produces WARNING/DIRECTIVE, so CAUTION rule applies elsewhere.
                            # But if logic produced CAUTION, we would check:
                            # if priority == AlertLevel.CAUTION and ac.state.position.altitude < 15.24: continue

                            self._raise_alert(
                                conflict_type="RUNWAY_OCCUPIED",
                                priority=priority,
                                runway_id=runway_id,
                                actor=ac,
                                target=occupant,
                                action="GO_AROUND",
                                time_to_conflict=ttr,
                                current_time=current_time
                            )

                    # Scenario B: Simultaneous Approach
                    for other_ac in approaching_aircraft:
                        if ac == other_ac: continue
                        
                        ttr_other = self.calculate_ttr(other_ac, runway)
                        time_diff = abs(ttr - ttr_other)
                        
                        if time_diff < 60.0: 
                            if ttr > ttr_other:
                                self._raise_alert(
                                    conflict_type="SIMULTANEOUS_APPROACH",
                                    priority=AlertLevel.WARNING,
                                    runway_id=runway_id,
                                    actor=ac,
                                    target=other_ac,
                                    action="ADJUST_SPEED",
                                    time_to_conflict=ttr,
                                    current_time=current_time
                                )
                
                # Scenario C: Multiple Aircraft on Runway (Runway Incursion/Collision Risk)
                if len(on_runway_aircraft) > 1:
                    # Iterate pairs
                    for i, ac_a in enumerate(on_runway_aircraft):  # pyre-ignore
                        for ac_b in on_runway_aircraft[i + 1:]:  # pyre-ignore
                            
                            # Determine actor/target.
                            # If one is ARRIVAL and one is DEPARTURE, usually ARRIVAL needs to GO AROUND (if airborne) or STOP (if on ground).
                            # DEPARTURE needs to ABORT or CLIMB.
                            
                            actor = ac_b
                            target = ac_a
                            if ac_a.flight_plan and ac_a.flight_plan.operation == OperationType.ARRIVAL:  # pyre-ignore
                                actor = ac_a
                                target = ac_b
                            
                            self._raise_alert(
                                conflict_type="RUNWAY_OCCUPIED",
                                priority=AlertLevel.CRITICAL,
                                runway_id=runway_id,
                                actor=actor,
                                target=target,
                                action="GO_AROUND", # Rejected Landing / Stop
                                time_to_conflict=0.0,
                                current_time=current_time
                            )

            # Clean up entry times for entities no longer on any runway
            for callsign in list(self.runway_entry_times.keys()):
                if callsign not in all_on_runway:
                    del self.runway_entry_times[callsign]

    def _raise_alert(self, conflict_type: str, priority: AlertLevel, runway_id: str, 
                     actor: Aircraft, target: Aircraft, action: str, time_to_conflict: float,
                     current_time: Optional[float] = None):
        
        conflict_id = f"{conflict_type}-{runway_id}-{actor.callsign}-{target.callsign}"
        
        # Generate Alert Object
        self._generate_alert(
            conflict_id=conflict_id,
            priority=priority.name,
            conflict_type=conflict_type,
            action=action,
            recipient=actor.callsign,
            runway=runway_id,
            coordinates=(actor.state.position.latitude, actor.state.position.longitude),
            time_to_conflict=time_to_conflict,
            current_time=current_time
        )
        
        # Also alert the target if on ground
        if conflict_type == "RUNWAY_OCCUPIED":
             # High-Speed Departure Logic
             target_action = "EXPEDITE_VACATE"
             is_target_dep = False
             if target.flight_plan:
                 is_target_dep = (target.flight_plan.operation == OperationType.DEPARTURE)
             else:
                 is_on_ground = target.state.position.altitude < 15.24
                 is_target_dep = is_on_ground and target.state.speed_kts > 80.0 and target.state.acceleration_mps2 >= -0.5
                 
             if target.state.speed_kts > 80.0 and is_target_dep:
                 target_action = "IMMEDIATE_CLIMB"
                  
             self._generate_alert(
                conflict_id=f"{conflict_id}-target",
                priority=priority.name,
                conflict_type=conflict_type,
                action=target_action,
                recipient=target.callsign,
                runway=runway_id,
                coordinates=(target.state.position.latitude, target.state.position.longitude),
                time_to_conflict=time_to_conflict,
                current_time=current_time
            )

    def _map_to_icao_priority(self, internal_priority: str) -> str:
        """
        Maps internal ARIPAS precision levels to ICAO Annex 14 / Doc 9870 standards.
        CRITICAL/DIRECTIVE -> EMERG (ALARM)
        WARNING -> ALERT
        CAUTION -> ADVISORY
        """
        mapping = {
            "CRITICAL": "EMERG",
            "DIRECTIVE": "EMERG",
            "WARNING": "ALERT",
            "CAUTION": "ADVISORY"
        }
        return mapping.get(internal_priority, "ADVISORY")

    def _generate_alert(self, conflict_id: str, priority: str, conflict_type: str, action: str, recipient: str, 
                        current_time: Optional[float] = None, **kwargs):
        if current_time is None:
            current_time = time.time()
        
        # Check for existing alert suppression
        if conflict_id in self.active_alerts:
            existing_alert = self.active_alerts[conflict_id]
            # Suppress ONLY if action is the same AND within 10 seconds
            if existing_alert.action == action and (current_time - self.last_alert_time.get(conflict_id, 0)) < 10.0:
                return

        alert = Alert(
            id=str(uuid.uuid4()),
            conflict_id=conflict_id,
            priority=priority,
            icao_priority=self._map_to_icao_priority(priority),
            conflict_type=conflict_type,
            action=action,
            recipient=recipient,
            runway=kwargs.get('runway'),
            coordinates=kwargs.get('coordinates'),
            timestamp=datetime.fromtimestamp(current_time, timezone.utc).isoformat().replace("+00:00", "Z")
        )
        if not validate_alert_integrity(alert):
             logging.warning(f"⚠️ [COMPLIANCE FAIL] Alert {alert.id} failed Annex 10/11 validation. Action '{action}' or Priority '{alert.icao_priority}' may be non-standard.")
             # We DO NOT block critical safety alerts even if non-compliant, but we log heavily.
             # Ideally, we would correct it, but for now we flag it.

        self.active_alerts[conflict_id] = alert
        self.last_alert_time[conflict_id] = current_time
        self.alerts.append(alert)
        self._send_acars_alert(alert)

    def _send_acars_alert(self, alert: Alert):
        """
        Routes the alert through the CommunicationManager which handles Channel Selection (LDACS/Satcom etc).
        """
        self.comm_manager.send_alert(alert)
        
        # Legacy Logging
        logging.info(f"[ALERT GENERATED] {alert.priority} {alert.action} for {alert.recipient}")

    def _create_runway_polygon(self, runway: Runway) -> List[Tuple[float, float]]:
        half_width = runway.width / 2
        heading_rad = math.radians(runway.heading)
        len_lat_comp = (runway.length * math.cos(heading_rad)) / METERS_PER_DEGREE_LAT
        len_lon_comp = (runway.length * math.sin(heading_rad)) / (EARTH_RADIUS_METERS * math.cos(math.radians(runway.threshold.latitude)) * (math.pi / 180))
        perp_heading_rad = heading_rad + math.pi / 2
        width_lat_comp = (half_width * math.cos(perp_heading_rad)) / METERS_PER_DEGREE_LAT
        width_lon_comp = (half_width * math.sin(perp_heading_rad)) / (EARTH_RADIUS_METERS * math.cos(math.radians(runway.threshold.latitude)) * (math.pi / 180))
        
        tlat, tlon = runway.threshold.latitude, runway.threshold.longitude
        
        p1 = (tlat - width_lat_comp, tlon - width_lon_comp)
        p2 = (tlat + width_lat_comp, tlon + width_lon_comp)
        p3 = (p2[0] + len_lat_comp, p2[1] + len_lon_comp)
        p4 = (p1[0] + len_lat_comp, p1[1] + len_lon_comp)

        return [p1, p2, p3, p4]

    def _point_in_runway_polygon(self, point: Tuple[float, float], runway: Runway) -> bool:
        if not runway.polygon or len(runway.polygon) < 3:
            return False
        lat, lon = point
        poly = runway.polygon
        inside = False
        j = len(poly) - 1
        for i in range(len(poly)):
            lat_i, lon_i = poly[i]
            lat_j, lon_j = poly[j]
            if ((lon_i > lon) != (lon_j > lon)) and \
               (lat < (lat_j - lat_i) * (lon - lon_i) / (lon_j - lon_i) + lat_i):
                inside = not inside
            j = i
        return inside

    def get_entity_position(self, entity_id: str) -> Optional[Position]:
        """Gets the position of any entity, whether aircraft or vehicle."""
        if entity_id in self.aircraft:
            return self.aircraft[entity_id].state.position
        if entity_id in self.vehicles:
            return self.vehicles[entity_id].get("position")
        return None

    def get_runway_occupant(self, runway_id: str) -> Optional[Tuple[str, str]]:
        runway = self.runways.get(runway_id)
        if not runway or not runway.polygon:
            return None

        # Check for aircraft on the runway
        for callsign, aircraft in self.aircraft.items():
            point = (aircraft.state.position.latitude, aircraft.state.position.longitude)
            if self._point_in_runway_polygon(point, runway):
                if aircraft.state.position.altitude < 10:  # meters
                    return callsign, 'aircraft'

        # Check for vehicles on the runway
        for vehicle_id, vehicle_data in self.vehicles.items():
            pos = vehicle_data.get("position")
            if pos:
                point = (pos.latitude, pos.longitude)
                if self._point_in_runway_polygon(point, runway):
                    return vehicle_id, 'vehicle'

        return None
        
    def check_runway_intersection(self, path: List[Tuple[float, Position]], runway: Runway) -> Optional[Tuple[float, Position]]:
        if not runway.polygon or not path:
            return None
        
        start_time = path[0][0]
        for ts, position in path:
            point = (position.latitude, position.longitude)
            # We only care about intersections at or near ground level
            if self._point_in_runway_polygon(point, runway) and position.altitude < 15: # 15 meters
                return ts - start_time, position
        return None

    def predict_path(self, callsign: str, time_horizon: float) -> List[Tuple[float, Position]]:
        aircraft = self.aircraft.get(callsign)
        if not aircraft:
            return []

        state = aircraft.state
        path = []
        dt = UPDATE_INTERVAL
        steps = int(time_horizon / dt)
        current_pos = state.position
        
        # Use standardized units directly
        current_speed_mps = state.speed_kts * 0.514444
        current_heading = state.heading
        current_accel_mps2 = state.acceleration_mps2
        
        start_time = time.time()
        path.append((start_time, current_pos))

        plan = aircraft.flight_plan
        if plan and plan.operation == OperationType.TAXI and plan.path_nodes and state.next_waypoint is not None:
             # Taxi logic placeholder
            pass
        else: # Airborne aircraft
            for i in range(steps):
                distance_moved = current_speed_mps * dt + 0.5 * current_accel_mps2 * dt**2
                current_speed_mps = max(0, current_speed_mps + current_accel_mps2 * dt)
                bearing_rad = math.radians(current_heading)
                lat_delta = (distance_moved * math.cos(bearing_rad)) / METERS_PER_DEGREE_LAT
                lon_scale = EARTH_RADIUS_METERS * math.cos(math.radians(current_pos.latitude)) * (math.pi / 180)
                lon_delta = (distance_moved * math.sin(bearing_rad)) / lon_scale
                new_lat = current_pos.latitude + lat_delta
                new_lon = current_pos.longitude + lon_delta
                
                new_alt = current_pos.altitude
                if plan and plan.operation == OperationType.ARRIVAL:
                    vsi_fpm = state.vertical_speed_fpm  # pyre-ignore
                    descent_rate_mps = vsi_fpm / 196.85
                    new_alt = max(0, current_pos.altitude + descent_rate_mps * dt)
                    
                current_pos = Position(new_lat, new_lon, new_alt)
                path.append((start_time + (i + 1) * dt, current_pos))
        return path
    
    def _haversine(self, pos1: Position, pos2: Position) -> float:
        phi1 = math.radians(pos1.latitude)
        phi2 = math.radians(pos2.latitude)
        delta_phi = math.radians(pos2.latitude - pos1.latitude)
        delta_lambda = math.radians(pos2.longitude - pos1.longitude)
        a = (math.sin(delta_phi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(delta_lambda/2)**2)
        return 2 * EARTH_RADIUS_METERS * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    def _calculate_bearing(self, pos1: Position, pos2: Position) -> float:
        phi1, phi2 = math.radians(pos1.latitude), math.radians(pos2.latitude)
        delta_lambda = math.radians(pos2.longitude - pos1.longitude)
        y = math.sin(delta_lambda) * math.cos(phi2)
        x = (math.cos(phi1)*math.sin(phi2) - math.sin(phi1)*math.cos(phi2)*math.cos(delta_lambda))
        return (math.degrees(math.atan2(y, x)) + 360) % 360

    def _pure_pursuit_steering(self, current_pos: Position, current_heading: float,
                              path: List[Position], lookahead: float) -> Tuple[float, Position]:
        if not path:
            return current_heading, current_pos
        
        for point in reversed(path):
            dist = self._haversine(current_pos, point)
            if dist >= lookahead:
                return self._calculate_bearing(current_pos, point), point
        
        return self._calculate_bearing(current_pos, path[-1]), path[-1]

    def _determine_priority(self, time_to_conflict: float) -> AlertLevel:
        if time_to_conflict is None:
            return AlertLevel.CAUTION
        if time_to_conflict <= self.warning_thresholds[AlertLevel.DIRECTIVE]:
            return AlertLevel.DIRECTIVE
        elif time_to_conflict <= self.warning_thresholds[AlertLevel.WARNING]:
            return AlertLevel.WARNING
        return AlertLevel.CAUTION

    def _clean_stale_alerts(self, current_time: Optional[float] = None):
        if current_time is None:
            current_time = time.time()
        stale_conflict_ids = [
            cid for cid, alert in self.active_alerts.items()
            if (current_time - self.last_alert_time.get(cid, 0)) > 30
        ]
        for cid in stale_conflict_ids:
            if cid in self.active_alerts:
                del self.active_alerts[cid]  # pyre-ignore
            if cid in self.last_alert_time:
                del self.last_alert_time[cid]  # pyre-ignore

    def _calculate_taxi_path(self, callsign: str):
        plan = self.flight_plans.get(callsign)
        if plan is None:
            return
        if not getattr(plan, "taxi_path", None) or self.kd_tree is None:
            return
        
        path_nodes = []
        for tw_name in plan.taxi_path:  # pyre-ignore
            if tw_name in self.taxiways:
                path_nodes.extend(self.taxiways[tw_name].nodes)  # pyre-ignore
        
        if path_nodes:
            unique_nodes = []
            seen_nodes = set()
            for node in path_nodes:
                node_tuple = (node.latitude, node.longitude)
                if node_tuple not in seen_nodes:
                    unique_nodes.append(node)
                    seen_nodes.add(node_tuple)
            
            plan.path_nodes = unique_nodes  # pyre-ignore
            if callsign in self.aircraft and plan.path_nodes:  # pyre-ignore
                self.aircraft[callsign].state.next_waypoint = 0