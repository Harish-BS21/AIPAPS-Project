import math
from typing import Dict, Set, Tuple, List
from Datatypes import Position  # pyre-ignore
from Constants import EARTH_RADIUS_METERS, METERS_PER_DEGREE_LAT  # pyre-ignore

class SpatialIndex:
    def __init__(self, cell_size: float = 0.001):
        self.cell_size = cell_size
        self.grid: Dict[Tuple[int, int], Set[str]] = {}
        self.positions: Dict[str, Position] = {}
        
    def _get_cell(self, lat: float, lon: float) -> Tuple[int, int]:
        return (int(lat / self.cell_size), int(lon / self.cell_size))
    
    def update_position(self, flight_num: str, position: Position):
        if flight_num in self.positions:
            old_cell = self._get_cell(self.positions[flight_num].latitude, 
                                      self.positions[flight_num].longitude)
            self.grid[old_cell].discard(flight_num)
        
        new_cell = self._get_cell(position.latitude, position.longitude)
        if new_cell not in self.grid:
            self.grid[new_cell] = set()
        self.grid[new_cell].add(flight_num)
        self.positions[flight_num] = position
        
    def remove_flight(self, flight_num: str):
        if flight_num in self.positions:
            old_cell = self._get_cell(self.positions[flight_num].latitude,
                                      self.positions[flight_num].longitude)
            self.grid[old_cell].discard(flight_num)
            self.positions.pop(flight_num, None)

    def get_nearby_flights(self, position: Position, radius: float) -> List[str]:
        lat_deg_radius = radius / METERS_PER_DEGREE_LAT
        cos_lat = math.cos(math.radians(position.latitude))
        lon_deg_radius = radius / (EARTH_RADIUS_METERS * cos_lat * (math.pi / 180))
        
        center_cell = self._get_cell(position.latitude, position.longitude)
        cell_span_lat = math.ceil(lat_deg_radius / self.cell_size)
        cell_span_lon = math.ceil(lon_deg_radius / self.cell_size)
        
        nearby_flights = set()
        for dx in range(-int(cell_span_lat), int(cell_span_lat) + 1):
            for dy in range(-int(cell_span_lon), int(cell_span_lon) + 1):
                cell = (center_cell[0] + dx, center_cell[1] + dy)
                nearby_flights.update(self.grid.get(cell, set()))
        
        return [f for f in nearby_flights 
                if self._haversine(position, self.positions[f]) <= radius]
    
    def _haversine(self, pos1: Position, pos2: Position) -> float:
        phi1 = math.radians(pos1.latitude)
        phi2 = math.radians(pos2.latitude)
        delta_phi = math.radians(pos2.latitude - pos1.latitude)
        delta_lambda = math.radians(pos2.longitude - pos1.longitude)
        
        a = (math.sin(delta_phi/2)**2 + 
             math.cos(phi1)*math.cos(phi2)*math.sin(delta_lambda/2)**2)
        return 2 * EARTH_RADIUS_METERS * math.atan2(math.sqrt(a), math.sqrt(1 - a))
