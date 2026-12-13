import random
import pygame
from src.config import WIDTH, HEIGHT, VEHICLE_SPECS
from src.core.road_network import RoadNetwork
from src.core.traffic_lights import TrafficLightController
from src.core.spawner import TrafficSpawner
from src.entities.vehicle import Vehicle
from src.entities.pedestrian import Pedestrian


class Simulation:
    def __init__(self) -> None:
        self.road_network = RoadNetwork()
        self.traffic_lights = TrafficLightController()
        self.spawner = TrafficSpawner()
        self.vehicles: list[Vehicle] = []
        self.pedestrians: list[Pedestrian] = []
        self.is_running: bool = True
        self._next_vehicle_id: int = 1

    def start(self) -> None:
        self.is_running = True

    def stop(self) -> None:
        self.is_running = False

    def toggle_running(self) -> None:
        self.is_running = not self.is_running

    def toggle_traffic_lights(self) -> None:
        self.traffic_lights.toggle()

    def clear_all(self) -> None:
        self.vehicles.clear()
        self.pedestrians.clear()

    def set_car_auto_level(self, level: str) -> None:
        self.spawner.set_car_level(level)

    def set_ped_auto_level(self, level: str) -> None:
        self.spawner.set_ped_level(level)

    def spawn_vehicle(self, road_side: str, vehicle_type: str) -> bool:
        """Dodaje pojazd na wlot: 'top', 'bottom', 'north' lub 'south'."""
        length = float(VEHICLE_SPECS[vehicle_type]["length"])

        if road_side in ("top", "bottom"):
            candidate_lanes = [0, 1] if road_side == "top" else [2, 3]
            random.shuffle(candidate_lanes)
            for lane in candidate_lanes:
                spawn_x = (WIDTH - length * 0.5 - 8.0) if road_side == "top" else (length * 0.5 + 8.0)
                if self._is_horizontal_spawn_clear(lane, spawn_x, length):
                    vehicle = Vehicle(self._next_vehicle_id, vehicle_type, lane=lane, entry_side=road_side)
                    self._next_vehicle_id += 1
                    self.vehicles.append(vehicle)
                    return True
            return False

        if road_side in ("north", "south"):
            spawn_y = (-length * 0.25) if road_side == "north" else (float(HEIGHT) + length * 0.25)
            if self._is_vertical_spawn_clear(road_side, spawn_y, length):
                vehicle = Vehicle(self._next_vehicle_id, vehicle_type, lane=None, entry_side=road_side)
                self._next_vehicle_id += 1
                self.vehicles.append(vehicle)
                return True
            return False

        return False

    def _is_horizontal_spawn_clear(self, lane: int, spawn_x: float, length: float) -> bool:
        for other in self.vehicles:
            if lane not in other.occupied_lanes():
                continue
            min_dist = (length + other.length) * 0.5 + 24.0
            if abs(other.x - spawn_x) < min_dist:
                return False
        return True

    def _is_vertical_spawn_clear(self, entry_side: str, spawn_y: float, length: float) -> bool:
        for other in self.vehicles:
            if other.state != "APPROACHING_VERTICAL" or other.entry_side != entry_side:
                continue
            min_dist = (length + other.length) * 0.5 + 26.0
            if abs(other.y - spawn_y) < min_dist:
                return False
        return True

    def spawn_pedestrian(self) -> None:
        self.pedestrians.append(Pedestrian(mode="main"))

    def spawn_side_pedestrian(self) -> None:
        side = random.choice(("north", "south"))
        self.pedestrians.append(Pedestrian(mode=side))

    def spawn_strolling_pedestrian(self) -> None:
        self.pedestrians.append(Pedestrian(mode="stroll"))

    def _collect_signal_demand(self) -> dict[str, bool]:
        demand = {"west": False, "east": False, "north": False, "south": False, "ped": False}
        for v in self.vehicles:
            grp = v.demand_group()
            if grp is not None:
                demand[grp] = True
        if any(p.is_waiting_for_signal() for p in self.pedestrians):
            demand["ped"] = True
        return demand

    def update(self, dt: float) -> None:
        if not self.is_running:
            return

        self.traffic_lights.update(dt, self._collect_signal_demand())
        self.spawner.update(dt, self)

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