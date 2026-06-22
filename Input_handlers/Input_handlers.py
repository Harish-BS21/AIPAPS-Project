import socket
from typing import TYPE_CHECKING, Optional, Any
if TYPE_CHECKING:
    from RIPS_core import RIPS  # Forward reference  # pyre-ignore

from Datatypes import FlightPlan, Position  # pyre-ignore
from datetime import datetime
import select
import json
import time
import threading
from Constants import (  # pyre-ignore
    AircraftType, OperationType, WarningPriority, ConflictType
)

class InputHandler:
    def __init__(self, rips: 'RIPS', port: int):
        self.rips = rips
        self.port = port
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        # Automatic port negotiation (bind up to 5 times if busy)
        for attempt in range(5):
            try:
                self.socket.bind(('0.0.0.0', self.port))
                print(f"Bound to port {self.port}")
                break
            except OSError:
                print(f"Port {self.port} busy, trying {self.port + 1}")
                self.port += 1
        else:
            raise RuntimeError("Could not find free port after 5 attempts")

        self.running: bool = False  # pyre-ignore
        self.thread: Optional[threading.Thread] = None  # pyre-ignore

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._run)
        self.thread.daemon = True  # pyre-ignore
        self.thread.start()  # pyre-ignore

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join()  # pyre-ignore
        self.socket.close()

    def _run(self):
        while self.running:
            try:
                ready = select.select([self.socket], [], [], 0.1)
                if ready[0]:
                    data, addr = self.socket.recvfrom(4096)
                    self.process_data(data)
            except Exception as e:
                print(f"InputHandler error: {e}")

    def process_data(self, data: bytes) -> None:
        raise NotImplementedError("Subclasses must implement process_data")

class RadarInput(InputHandler):
    def process_data(self, data: bytes) -> None:
        try:
            msg = json.loads(data.decode())
            position = Position(
                latitude=msg['position']['latitude'],
                longitude=msg['position']['longitude'],
                altitude=msg['position']['altitude'],
                timestamp=msg.get('timestamp', time.time())
            )
            self.rips.update_radar(
                msg['callsign'],
                position,
                msg['speed'],
                msg['heading'],
                msg.get('acceleration', 0.0)
            )
        except Exception as e:
            print(f"Radar data error: {e}")

class FlightPlanInput(InputHandler):
    def process_data(self, data: bytes) -> None:
        try:
            msg = json.loads(data.decode())
            fp = FlightPlan(
                flight_number=msg['flight_number'],
                aircraft_type=AircraftType[msg['aircraft_type']],
                operation=OperationType[msg['operation']],
                scheduled_time=datetime.fromisoformat(msg['scheduled_time']),
                estimated_time=datetime.fromisoformat(msg['estimated_time']),
                assigned_runway=msg['assigned_runway'],
                assigned_gate=msg['assigned_gate'],
                taxi_path=msg.get('taxi_path')
            )
            self.rips.update_flight_plan(fp)
        except Exception as e:
            print(f"FlightPlan error: {e}")

class WeatherInput(InputHandler):
    def process_data(self, data: bytes) -> None:
        try:
            msg = json.loads(data.decode())
            self.rips.update_weather(
                msg['visibility'],
                msg['wind_speed'],
                msg.get('precipitation', 0.0)
            )
        except Exception as e:
            print(f"Weather error: {e}")

class VehicleInput(InputHandler):
    def process_data(self, data: bytes) -> None:
        try:
            msg = json.loads(data.decode())
            self.rips.vehicles[msg['id']] = {
                "position": Position(
                    latitude=msg['position']['latitude'],
                    longitude=msg['position']['longitude'],
                    altitude=msg['position'].get('altitude', 0)
                ),
                "type": msg['type']
            }
        except Exception as e:
            print(f"Vehicle error: {e}")

class TaxiPlanInput(InputHandler):
    def process_data(self, data: bytes) -> None:
        try:
            msg = json.loads(data.decode())
            # Stub for unsupported TaxiPlan update feature that caused Pylance argument crashes
            pass
        except Exception as e:
            print(f"TaxiPlan error: {e}")
