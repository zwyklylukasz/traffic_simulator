from __future__ import annotations
import random
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.core.simulation import Simulation


class TrafficSpawner:
    # (min_odstęp_s, max_odstęp_s, limit_obiektów_na_planszy)
    CAR_PRESETS: dict[str, tuple[float, float, int] | None] = {
        "off": None,
        "low": (3.8, 6.2, 8),
        "medium": (2.1, 3.6, 14),
        "high": (1.2, 2.1, 20),
    }

    PED_PRESETS: dict[str, tuple[float, float, int] | None] = {
        "off": None,
        "low": (6.0, 10.0, 4),
        "medium": (3.2, 5.8, 8),
        "high": (1.8, 3.4, 13),
    }

    VEHICLE_TYPES = ["slow", "average", "fast"]
    VEHICLE_WEIGHTS = [0.22, 0.50, 0.28]

    def __init__(self) -> None:
        self.car_level: str = "off"
        self.ped_level: str = "off"
        self._car_timer: float = 0.0
        self._ped_timer: float = 0.0

    def set_car_level(self, level: str) -> None:
        if level not in self.CAR_PRESETS:
            return
        was_off = self.car_level == "off"
        self.car_level = level
        if level == "off":
            self._car_timer = 0.0
        elif was_off:
            # Szybki pierwszy spawn po włączeniu trybu auto
            self._car_timer = 0.2
        else:
            preset = self.CAR_PRESETS[level]
            if preset is not None:
                self._car_timer = min(self._car_timer, preset[1])

    def set_ped_level(self, level: str) -> None:
        if level not in self.PED_PRESETS:
            return
        was_off = self.ped_level == "off"
        self.ped_level = level
        if level == "off":
            self._ped_timer = 0.0
        elif was_off:
            self._ped_timer = 0.35
        else:
            preset = self.PED_PRESETS[level]
            if preset is not None:
                self._ped_timer = min(self._ped_timer, preset[1])

    def update(self, dt: float, simulation: Simulation) -> None:
        self._update_cars(dt, simulation)
        self._update_pedestrians(dt, simulation)

    def _update_cars(self, dt: float, simulation: Simulation) -> None:
        preset = self.CAR_PRESETS[self.car_level]
        if preset is None:
            return

        min_t, max_t, max_count = preset
        self._car_timer -= dt
        if self._car_timer > 0.0:
            return

        if len(simulation.vehicles) >= max_count:
            self._car_timer = 0.6
            return

        v_type = random.choices(self.VEHICLE_TYPES, weights=self.VEHICLE_WEIGHTS, k=1)[0]

        # Główna droga dostaje większy udział ruchu niż podporządkowane ulice boczne
        primary = random.choices(["top", "bottom", "north", "south"], weights=[0.33, 0.33, 0.17, 0.17], k=1)[0]
        fallbacks = [s for s in ("top", "bottom", "north", "south") if s != primary]
        random.shuffle(fallbacks)

        spawned = False
        for side in [primary, *fallbacks]:
            if simulation.spawn_vehicle(side, v_type):
                spawned = True
                break

        self._car_timer = random.uniform(min_t, max_t) if spawned else 0.4

    def _update_pedestrians(self, dt: float, simulation: Simulation) -> None:
        preset = self.PED_PRESETS[self.ped_level]
        if preset is None:
            return

        min_t, max_t, max_count = preset
        self._ped_timer -= dt
        if self._ped_timer > 0.0:
            return

        if len(simulation.pedestrians) >= max_count:
            self._ped_timer = 0.8
            return

        if random.random() < 0.55:
            simulation.spawn_pedestrian()
        else:
            simulation.spawn_side_pedestrian()

        self._ped_timer = random.uniform(min_t, max_t)