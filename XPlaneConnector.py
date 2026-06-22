import sys
# Force UTF-8 encoding for stdout/stderr to prevent CP1252 encoding errors on Windows
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

import socket
import struct
import threading
import time
from typing import Dict, Optional, Tuple
from Datatypes import AircraftState, Position

class XPlaneConnector:
    """
    Connects to X-Plane 11 via UDP to receive aircraft state.
    Binds to Port 49000 (standard X-Plane output).
    Expects Data Refs:
      3:  Speeds (VindKias, VtrueKt, VtrueMph)
      17: Pitch, Roll, Headings
      20: Latitude, Longitude, Altitude
    """
    def __init__(self, ip="127.0.0.1", port=49000):
        self.ip = ip
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(1.0) # Non-blocking with timeout
        self.running = False
        
        # State Storage
        self.current_state: Dict[str, float] = {}
        self.last_update: float = 0.0
        self.lock = threading.Lock()
        
        # Default initialization
        self.current_state = {
            "lat": 0.0, "lon": 0.0, "alt_ft": 0.0,
            "heading": 0.0, "speed_kts": 0.0,
            "pitch": 0.0, "roll": 0.0
        }

    def start(self):
        """Starts the background listener thread."""
        try:
            self.sock.bind((self.ip, self.port))
            print(f"✅ X-Plane UDP Listener bound to {self.ip}:{self.port}")
        except Exception as e:
            print(f"❌ Failed to bind X-Plane port: {e}")
            return

        self.running = True
        self.thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if hasattr(self, 'thread'):
            self.thread.join(timeout=1.0)
        self.sock.close()

    def _listen_loop(self):
        while self.running:
            try:
                data, _ = self.sock.recvfrom(2048) # Standard packet is small
                self._parse_packet(data)
            except socket.timeout:
                continue
            except Exception as e:
                print(f"UDP Error: {e}")
                time.sleep(1)

    def _parse_packet(self, data):
        """
        Parses the specific X-Plane binary format:
        Header: 5 bytes b'DATA<'
        Followed by N * 36 bytes chunks? No, standard is:
        ID (4 bytes int) + 8 floats (32 bytes) = 36 bytes per data ref.
        Wait, standard structure:
        Header: 5 bytes (DATA<)
        Then sets of: Index (4b int) + 8 * Data (4b float) = 36 bytes total per row.
        """
        if len(data) < 5 or data[:5] != b'DATA<':
            return
            
        # Strip header
        content = data[5:]
        num_datasets = len(content) // 36
        
        with self.lock:
            for i in range(num_datasets):
                chunk = content[i*36 : (i+1)*36]
                if len(chunk) != 36: continue
                
                # Unpack Index (int) + 8 floats
                # 'I' = unsigned int, '8f' = 8 floats
                values = struct.unpack('<I8f', chunk)
                index = values[0]
                data_vals = values[1:] # tuple of 8
                
                if index == 3: # Speeds
                    # [0] vind_kias, [1] keas, [2] true_kt, [3] true_mph
                    self.current_state["speed_kts"] = data_vals[2] 
                    
                elif index == 17: # Pitch, Roll, Headings
                    # [0] pitch, [1] roll, [2] hding_true, [3] hding_mag
                    self.current_state["pitch"] = data_vals[0]
                    self.current_state["roll"] = data_vals[1]
                    self.current_state["heading"] = data_vals[2] # Use True heading
                    
                elif index == 20: # Lat, Lon, Alt
                    # [0] lat, [1] lon, [2] alt_ft_msl, [3] alt_ft_agl, [4] on_rwy, [5] alt_ind
                    self.current_state["lat"] = data_vals[0]
                    self.current_state["lon"] = data_vals[1]
                    self.current_state["alt_ft"] = data_vals[2]
            
                self.current_state["alt_ft"] = data_vals[2]
            
            self.last_update = time.time()

    def send_text(self, message: str, x: int = 50, y: int = 50):
        """
        Sends a text message to be displayed on the X-Plane screen.
        Uses the 'TEXT' command: Header(5) + x(4) + y(4) + msg(len)
        x, y are screen coordinates (pixels). Use -1 for default.
        """
        try:
            # Header: 'TEXT' + null byte
            header = b'TEXT\x00'
            
            # Position: x, y (integers)
            pos = struct.pack('<ii', x, y)
            
            # Message: string encoded to bytes + null terminator
            msg_bytes = message.encode('utf-8') + b'\x00'
            msg_len = len(msg_bytes)
            
            # Pad the message to ensure the packet is a valid size if necessary
            # (X-Plane usually just takes the string)
            
            packet = header + pos + msg_bytes
            
            self.sock.sendto(packet, (self.ip, self.port))
        except Exception as e:
            print(f"Failed to send text to X-Plane: {e}")

    def get_ownship_state(self) -> Optional[AircraftState]:
        """Returns the current state converted to ARIPAS AircraftState format."""
        with self.lock:
            if time.time() - self.last_update > 2.0:
                return None # Data stale
            
            # Convert units
            lat = self.current_state["lat"]
            lon = self.current_state["lon"]
            alt_m = self.current_state["alt_ft"] * 0.3048
            
            return AircraftState(
                position=Position(lat, lon, alt_m),
                speed_kts=self.current_state["speed_kts"],
                heading=self.current_state["heading"],
                vertical_speed_fpm=0.0, # Not currently parsing Index 4 (Mach/VVI)
                acceleration_mps2=0.0
            )

if __name__ == "__main__":
    print("Testing X-Plane Connector...")
    connector = XPlaneConnector()
    connector.start()
    try:
        while True:
            state = connector.get_ownship_state()
            if state:
                print(f"Lat: {state.position.latitude:.4f}, Lon: {state.position.longitude:.4f}, Alt: {state.position.altitude:.1f}m, Spd: {state.speed_kts:.1f}kts")
            else:
                print("Waiting for X-Plane data...")
            time.sleep(1)
    except KeyboardInterrupt:
        connector.stop()
