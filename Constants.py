from enum import Enum, auto

# ---------------------------
# Conversion Factors & Geodesy
# ---------------------------
KNOTS_TO_MPS = 0.514444  # knots to meters per second
EARTH_RADIUS_METERS = 6371000  # radius of Earth in meters
METERS_PER_DEGREE_LAT = 111132.954  # average meters per degree of latitude

# ---------------------------
# System Timing Parameters
# ---------------------------
UPDATE_INTERVAL = 1  # seconds
TAXI_LOOKAHEAD_SECONDS = 3.0  # seconds
MIN_TAXI_LOOKAHEAD_DISTANCE = 10.0  # meters
MAX_TAXI_TURN_RATE_DPS = 5.0  # degrees per second
TAXI_WAYPOINT_PROXIMITY = 7.0  # meters
WARNING_TIME_HORIZON = 120  # seconds
RUNWAY_CROSSING_WINDOW_SECONDS = 30.0  # seconds
MIN_ALERT_TIME = 60  # Minimum seconds before conflict to trigger alert

# ---------------------------
# Port Definitions for Input Handlers
# ---------------------------
RADAR_PORT = 5000
FLIGHT_PLAN_PORT = 5001
TAXI_PLAN_PORT = 5002
WEATHER_PORT = 5003
VEHICLE_PORT = 5004

# ---------------------------
# ICAO Standards / Keywords
# ---------------------------
ICAO_ALERT_PRIORITIES = ["EMERG", "ALERT", "ADVISORY"]  # matches with WarningPriority Enum
ICAO_CONFLICT_TYPES = ["AIRCRAFT", "VEHICLE", "DEBRIS", "OBSTRUCTION"]  # matches ConflictType
ICAO_ACTIONS = ["GO_AROUND", "HOLD_SHORT", "MONITOR", "STOP", "EXPEDITE", "ADJUST_SPEED", "IMMEDIATE_CLIMB", "EXPEDITE_VACATE"]

# ---------------------------
# Enumerations
# ---------------------------
class AircraftType(Enum):
    HEAVY = auto()
    MEDIUM = auto()
    LIGHT = auto()
    REGIONAL= auto()

class OperationType(Enum):
    ARRIVAL = auto()
    DEPARTURE = auto()
    TAXI = auto()

class WarningPriority(Enum):
    CAUTION = auto()
    WARNING = auto()
    CRITICAL = auto()

class ConflictType(Enum):
    RUNWAY_INCURSION = auto()
    RUNWAY_CROSSING = auto()
    VEHICLE_CONFLICT = auto()
    DEBRIS_ON_RUNWAY = auto()
    OBSTRUCTION = auto()
