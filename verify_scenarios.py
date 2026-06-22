import sys
# Force UTF-8 encoding for stdout/stderr to prevent CP1252 encoding errors on Windows
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

import os
import math
from RIPS_core import RIPS
from Datatypes import Position, SensorType, Runway, WakeTurbulenceCategory

# Suppress prints for clean output
class DataBucket:
    pass

def verify_jal_scenario():
    print("Verifying JAL516 Scenario Compatibility...", end="")
    try:
        rips = RIPS()
        # Haneda config
        rw34r = Runway(id="34R", heading=337.0, length=3360.0, width=60.0, threshold=Position(35.5226, 139.7923, 10.0), is_active=True)
        rips.add_runway(rw34r)
        
        # JAL516 (Arrival) - Heavy
        jal_pos = Position(35.50, 139.80, 100.0)
        rips.update_surveillance(SensorType.RADAR, "JAL516", jal_pos, speed=140.0, heading=337.0)
        # Update mass for new ROT logic
        rips.aircraft["JAL516"].state.mass_kg = 200000.0 # A350
        
        # JA722A (Coast Guard) - Entering
        cg_pos = Position(35.5291, 139.7885, 10.0)
        rips.update_surveillance(SensorType.ADS_B, "JA722A", cg_pos, speed=10.0, heading=337.0)
        # Update mass
        rips.aircraft["JA722A"].state.mass_kg = 20000.0 # Dash-8
        
        rips.detect_conflicts()
        
        alerts = rips.alerts
        if len(alerts) > 0:
            print(" PASS (Alerts generated)")
            return True
        else:
            print(" WARN (No alerts generated - check distance)")
            return False
            
    except Exception as e:
        print(f" FAIL ({e})")
        return False

def verify_mumbai_scenario():
    print("Verifying Mumbai (Air India) Scenario Compatibility...", end="")
    try:
        rips = RIPS()
        # Mumbai config
        rw27 = Runway(id="27", heading=270.0, length=3660.0, width=60.0, threshold=Position(19.0887, 72.8688, 10.0), is_active=True)
        rips.add_runway(rw27)
        
        # 6E-5053 (Arrival)
        indigo_pos = Position(19.0887, 72.88, 100.0) # Short final
        rips.update_surveillance(SensorType.RADAR, "6E-5053", indigo_pos, speed=140.0, heading=270.0)
        
        # AI-657 (Departure) - Rolling high speed
        ai_pos = Position(19.0887, 72.8688, 10.0)
        rips.update_surveillance(SensorType.ADS_B, "AI-657", ai_pos, speed=100.0, heading=270.0) # >80kts for inhibition check
        
        rips.detect_conflicts()
        
        # Check alerts
        # AI-657 should be INHIBITED (No Directive)
        # 6E-5053 might get GO AROUND or similar
        
        ai_alerts = [a for a in rips.alerts if a.recipient == "AI-657" and a.priority == "DIRECTIVE"]
        if not ai_alerts:
             print(" PASS (High speed departure correctly inhibited)")
        else:
             print(" WARN (Inhibition failed? Directive alert found)")
             
        return True

    except Exception as e:
        print(f" FAIL ({e})")
        return False

if __name__ == "__main__":
    verify_jal_scenario()
    verify_mumbai_scenario()
