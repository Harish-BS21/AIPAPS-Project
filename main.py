from RIPS_core import RIPS  # pyre-ignore
from Input_handlers.Input_handlers import RadarInput, FlightPlanInput, WeatherInput, VehicleInput, TaxiPlanInput  # pyre-ignore
from Constants import *  # pyre-ignore
from Simulatormain2 import EnhancedAirportSimulator  # type: ignore
import threading
import time
import logging
import json
from Datatypes import Position  # pyre-ignore
import os
from typing import Any

logging.basicConfig(
    filename="system_status.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

def main():
    RIPS_core = RIPS()
    
    # The input handlers are set up for potential external data feeds.
    # The simulator currently bypasses them by calling RIPS methods directly.
    RIPS_core.input_handlers.extend([
        RadarInput(RIPS_core, RADAR_PORT),  # pyre-ignore
        FlightPlanInput(RIPS_core, FLIGHT_PLAN_PORT),  # pyre-ignore
        WeatherInput(RIPS_core, WEATHER_PORT),  # pyre-ignore
        VehicleInput(RIPS_core, VEHICLE_PORT),  # pyre-ignore
        TaxiPlanInput(RIPS_core, TAXI_PLAN_PORT)  # pyre-ignore
    ])
    RIPS_core.start()
    
    simulator = EnhancedAirportSimulator(RIPS_core)
    simulator.initialize_scenario()
    simulator.start_simulation()
    
    # REMOVED: The redundant continuous_detection thread. 
    # The simulator's loop is now the single source of calls to detect_conflicts().

    try:
        print("System running. Press Ctrl+C to stop.")
        logging.info("System started successfully.")
        while simulator.running:
            save_dashboard_data(RIPS_core)
            time.sleep(1)
    except KeyboardInterrupt:
        logging.info("System shut down by user.")
        print("\nSystem shut down")
    finally:
        RIPS_core.stop()
        simulator.stop_simulation()
        logging.info("Resources cleaned up. System terminated.")

def save_dashboard_data(rips: RIPS):
    aircraft_data = []
    for cs, ac in rips.aircraft.items():
        aircraft_data.append({
            "callsign": cs,
            "lat": ac.state.position.latitude,
            "lon": ac.state.position.longitude,
            "alt": ac.state.position.altitude,
            "speed": ac.state.speed_kts,
            "heading": ac.state.heading
        })

    alerts_data = []
    for a in rips.alerts[-10:]: # Get last 10 alerts
        alert_item: dict[str, Any] = {
            "timestamp": a.timestamp,
            "priority": a.priority,
            "conflict_type": a.conflict_type,
            "action": a.action,
            "recipient": a.recipient,
        }
        if a.coordinates:
            coords = a.coordinates
            if isinstance(coords, Position):
                alert_item["coordinates"] = (coords.latitude, coords.longitude)
            else:
                alert_item["coordinates"] = coords
        alerts_data.append(alert_item)

    data = {
        "aircraft": aircraft_data,
        "alerts": alerts_data,
        "acars_sent": getattr(rips, "acars_sent", [])[-10:],  # pyre-ignore
        "acars_alerts": getattr(rips, "acars_alerts", [])[-10:],  # pyre-ignore
        "weather": getattr(rips, "weather", {})  # ADDED weather data
    }

    dashboard_file = os.path.join(os.path.dirname(__file__), "dashboard_data.json")
    with open(dashboard_file, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()
