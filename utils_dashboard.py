import json
import os
from datetime import datetime

DASHBOARD_FILE = "dashboard_data.json"

def update_dashboard_json(rips, simulation_time=0):
    """
    Exports the current state of RIPS to a JSON file for the dashboard.
    """
    data = {
        "aircraft": [],
        "alerts": [],
        "weather": rips.weather,
        "simulation_time": simulation_time,
        "last_update": datetime.utcnow().isoformat()
    }
    
    # Extract Aircraft Data
    for callsign, ac in rips.aircraft.items():
        data["aircraft"].append({
            "callsign": callsign,
            "lat": ac.state.position.latitude,
            "lon": ac.state.position.longitude,
            "alt": ac.state.position.altitude / 0.3048, # Convert m to ft
            "speed": ac.state.speed_kts,
            "heading": ac.state.heading,
            "on_ground": ac.state.on_ground
        })
        
    # Extract Alerts
    # We want ALL active alerts
    for alert in rips.alerts:
        # Check if alert is still relevant (in active_alerts) or just show recent?
        # Simulation scripts filter alerts differently, here we dump all generated alerts 
        # that are arguably "active" or recent. 
        # For simplicity, let's dump the full list but dashboard might need to filter by time.
        # Better: Dump rips.active_alerts structure + recent history
        pass

    # Actually, RIPS.alerts grows indefinitely. We should only show active ones.
    # But for the dashboard to show *triggered* alerts, we might want the recent ones.
    # Let's use rips.flights logic: show what's happening NOW.
    
    current_active_ids = rips.active_alerts.keys()
    
    # Filter alerts that are active or very recent (< 10s old)
    active_alerts_list = []
    current_time_epoch = datetime.utcnow().timestamp() # Approximation if rips uses time.time()
    
    # Use RIPS internal list
    for alert in rips.alerts:
        # Simple check: is it in active_alerts?
         if alert.conflict_id in current_active_ids:
             active_alerts_list.append({
                "id": alert.id,
                "priority": alert.priority,
                "icao_priority": alert.icao_priority, # KEY ADDITION
                "conflict_type": alert.conflict_type,
                "action": alert.action,
                "recipient": alert.recipient,
                "runway": alert.runway
             })

    data["alerts"] = active_alerts_list
        
    try:
        with open(DASHBOARD_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"Error updating dashboard: {e}")
