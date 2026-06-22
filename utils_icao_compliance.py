from typing import Optional, List, Tuple
import logging
from Constants import ICAO_ALERT_PRIORITIES, ICAO_CONFLICT_TYPES, ICAO_ACTIONS, WarningPriority, ConflictType

# Configure distinct logger for compliance violations
logger = logging.getLogger("ICAO_Compliance")

def validate_alert_format(alert: dict) -> bool:
    """
    Checks if the alert dictionary has all required keys for internal processing.
    """
    required_keys = ["priority", "alert_id", "timestamp", "recipient", "runway", "conflict_type", "action"]
    return all(k in alert for k in required_keys)

def is_icao_priority(priority: str) -> bool:
    """
    Annex 11: Priority must be one of EMERG, ALERT, ADVISORY.
    """
    return priority in ICAO_ALERT_PRIORITIES

def validate_icao_phraseology(action: str) -> bool:
    """
    Annex 10: Ensures action strings match standard phraseology to avoid ambiguity.
    """
    if action not in ICAO_ACTIONS:
        logger.warning(f"NON-COMPLIANT PHRASEOLOGY: '{action}' is not in ICAO standard set {ICAO_ACTIONS}")
        return False
    return True

def validate_alert_integrity(alert_obj) -> bool:
    """
    Annex 15: Validates data integrity (completeness and type correctness).
    """
    if not alert_obj.id or not isinstance(alert_obj.id, str):
        return False
    
    # Check if priority is valid
    if not is_icao_priority(alert_obj.icao_priority):
        logger.warning(f"NON-COMPLIANT PRIORITY: Type '{alert_obj.icao_priority}' invalid.")
        return False

    # Check phraseology
    if not validate_icao_phraseology(alert_obj.action):
        return False
        
    return True
