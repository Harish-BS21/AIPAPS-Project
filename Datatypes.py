from typing import Optional, List, Tuple, Dict, Set
import uuid
import time
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum, auto

# Re-exporting constants if they exist, otherwise defining local enums for safety
# Ideally these should come from Constants.py, but we define them here for self-containment if needed
# or rely on the imports as before.
from Constants import AircraftType, OperationType, WarningPriority, ConflictType  # pyre-ignore

class SensorType(Enum):
    RADAR = auto()
    ADS_B = auto()
    MLAT = auto()
    GPS = auto()
    TCAS = auto()
    LDACS = auto()

class WakeTurbulenceCategory(Enum):
    LIGHT = auto()
    MEDIUM = auto()
    HEAVY = auto()

class AlertLevel(Enum):
    CAUTION = "CAUTION"       # Potential conflict > 15s away
    WARNING = "WARNING"       # Conflict < 15s but above Decision Altitude
    DIRECTIVE = "DIRECTIVE"   # Imminent conflict, immediate action required
    CRITICAL = "CRITICAL"     # Collision imminent, emergency action required

@dataclass
class Position:
    latitude: float
    longitude: float
    altitude: float # Feet or Meters? Standardizing on Meters for internal logic
    timestamp: float = field(default_factory=time.time)
    accuracy_radius: float = 0.0 # Meters, for fusion uncertainty

@dataclass
class AircraftState:
    # --- Core Physics (Standardized Units) ---
    position: Position
    speed_kts: float = 0.0
    heading: float = 0.0
    vertical_speed_fpm: float = 0.0
    acceleration_mps2: float = 0.0
    
    # --- Aircraft Characteristics (Defaults provided to prevent crashes) ---
    mass_kg: float = 50000.0 # Default to medium jet
    wake_category: Optional[WakeTurbulenceCategory] = None
    flap_setting: int = 0
    engine_thrust_level: float = 0.0
    
    # --- Navigation & Intent ---
    next_waypoint: Optional[int] = None
    on_ground: bool = False
    
    # --- Fusion Metadata ---
    last_update_time: float = field(default_factory=time.time)
    source_sensors: Set[SensorType] = field(default_factory=set)
    confidence: float = 1.0 # 0.0 to 1.0
    integrity_flag: bool = False # True if unreliable

@dataclass
class Runway:
    id: str
    threshold: Position
    heading: float
    length: float
    width: float
    polygon: Optional[List[Tuple[float, float]]] = None
    is_active: bool = True

@dataclass
class Taxiway:
    id: str
    nodes: List[Position]
    width: float

@dataclass
class FlightPlan:
    flight_number: str
    aircraft_type: AircraftType
    operation: OperationType
    scheduled_time: datetime
    estimated_time: datetime
    assigned_runway: str
    assigned_gate: str
    taxi_path: Optional[List[str]] = None
    path_nodes: Optional[List[Position]] = None

@dataclass
class RunwayConflictWarning:
    conflict_id: str
    incoming_flight: str
    occupying_flight: str
    runway_id: str
    time_to_conflict: float
    priority: WarningPriority
    conflict_type: ConflictType
    first_detected: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)

@dataclass
class Aircraft:
    callsign: str
    state: AircraftState
    flight_plan: Optional[FlightPlan] = None
    last_clearance: Optional[str] = None

@dataclass
class Alert:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    conflict_id: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    priority: str = "ADVISORY" # Should map to AlertLevel values
    runway: Optional[str] = None
    conflict_type: Optional[str] = None
    action: Optional[str] = None
    coordinates: Optional[Tuple[float, float]] = None
    recipient: Optional[str] = None
    acknowledged: bool = False
    icao_priority: Optional[str] = None # ICAO Standard: EMERG, ALERT, ADVISORY
