import random
import pygame
from src.config import WIDTH, VEHICLE_SPECS
from src.core.road_network import RoadNetwork
from src.core.traffic_lights import TrafficLightController
from src.entities.vehicle import Vehicle
from src.entities.pedestrian import Pedestrian


class Simulation:
    def __init__(self) -> None:
        self.road_network = RoadNetwork()
        self.traffic_lights = TrafficLightController()
        self.vehicles: list[Vehicle] = []
        self.pedestrians: list[Pedestrian] = []
        self.is_running: bool = True
        self._next_vehicle_id: int = 1

    def start(self) -> None:
        self.is_running = True

    def stop(self) -> None:
        self.is_running = False

    def spawn_vehicle(self, road_side: str, vehicle_type: str) -> bool:
        candidate_lanes = [0, 1] if road_side == "top" else [2, 3]
        random.shuffle(candidate_lanes)
        length = float(VEHICLE_SPECS[vehicle_type]["length"])

        for lane in candidate_lanes:
            spawn_x = (WIDTH - length * 0.5 - 8.0) if road_side == "top" else (length * 0.5 + 8.0)
            if self._is_spawn_clear(lane, spawn_x, length):
                vehicle = Vehicle(self._next_vehicle_id, vehicle_type, lane)
                self._next_vehicle_id += 1
                self.vehicles.append(vehicle)
                return True
        return False

    def _is_spawn_clear(self, lane: int, spawn_x: float, length: float) -> bool:
        for other in self.vehicles:
            if lane not in other.occupied_lanes():
                continue
            min_dist = (length + other.length) * 0.5 + 24.0
            if abs(other.x - spawn_x) < min_dist:
                return False
        return True

    def spawn_pedestrian(self) -> None:
        self.pedestrians.append(Pedestrian(crosswalk="main"))

    def spawn_side_pedestrian(self) -> None:
        side = random.choice(("north", "south"))
        self.pedestrians.append(Pedestrian(crosswalk=side))

    def update(self, dt: float) -> None:
        if not self.is_running:
            return

        self.traffic_lights.update(dt)

        for ped in self.pedestrians:
            ped.update(dt, self.vehicles, self.traffic_lights)

        for vehicle in self.vehicles:
            vehicle.update(dt, self.vehicles, self.pedestrians, self.traffic_lights)

        self.vehicles = [v for v in self.vehicles if not v.is_offscreen()]
        self.pedestrians = [p for p in self.pedestrians if not p.is_offscreen()]

    def draw(self, surface: pygame.Surface) -> None:
        self.road_network.draw(surface)
        for ped in self.pedestrians:
            ped.draw(surface)
        for vehicle in self.vehicles:
            vehicle.draw(surface)
        self.traffic_lights.draw(surface)