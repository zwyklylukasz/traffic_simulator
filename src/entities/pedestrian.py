from __future__ import annotations
import random
from typing import TYPE_CHECKING
import pygame
from src.config import (
    CROSSWALK_CENTER_X,
    H_ROAD_TOP,
    H_ROAD_MID,
    H_ROAD_BOTTOM,
    V_ROAD_LEFT,
    V_ROAD_RIGHT,
    NORTH_CROSSWALK_CENTER_Y,
    SOUTH_CROSSWALK_CENTER_Y,
    PEDESTRIAN_SPEED,
)
from src.ui.sprites import load_or_create_pedestrian_frames
from src.core.collision import (
    can_pedestrian_enter_carriageway,
    can_pedestrian_enter_side_crosswalk,
)

if TYPE_CHECKING:
    from src.entities.vehicle import Vehicle
    from src.core.traffic_lights import TrafficLightController


class Pedestrian:
    def __init__(self, crosswalk: str = "main", direction: int | None = None) -> None:
        self.crosswalk = crosswalk
        self.direction = direction if direction in (-1, 1) else random.choice((-1, 1))
        self.speed = PEDESTRIAN_SPEED + random.uniform(-4.0, 6.0)

        if self.crosswalk == "main":
            self.x = float(CROSSWALK_CENTER_X + random.randint(-15, 15))
            self.y = float(H_ROAD_TOP - 22) if self.direction == 1 else float(H_ROAD_BOTTOM + 22)
        else:
            center_y = NORTH_CROSSWALK_CENTER_Y if self.crosswalk == "north" else SOUTH_CROSSWALK_CENTER_Y
            self.y = float(center_y + random.randint(-13, 13))
            self.x = float(V_ROAD_LEFT - 18) if self.direction == 1 else float(V_ROAD_RIGHT + 18)

        self.frames = load_or_create_pedestrian_frames()
        self.frame_idx = 0
        self.anim_timer = 0.0
        self.is_moving = True

    def is_waiting_for_signal(self) -> bool:
        """Zwraca True, gdy pieszy stoi lub dochodzi do krawężnika i potrzebuje zielonego światła."""
        if self.crosswalk == "main":
            if self.direction == 1:
                return H_ROAD_TOP - 24.0 <= self.y <= H_ROAD_TOP - 2.0
            return H_ROAD_BOTTOM + 2.0 <= self.y <= H_ROAD_BOTTOM + 24.0
        if self.direction == 1:
            return V_ROAD_LEFT - 20.0 <= self.x <= V_ROAD_LEFT - 2.0
        return V_ROAD_RIGHT + 2.0 <= self.x <= V_ROAD_RIGHT + 20.0

    def update(
        self,
        dt: float,
        vehicles: list[Vehicle],
        traffic_lights: TrafficLightController,
    ) -> None:
        if self.crosswalk == "main":
            self._update_main_crosswalk(dt, vehicles, traffic_lights)
        else:
            self._update_side_crosswalk(dt, vehicles, traffic_lights)

    def _update_main_crosswalk(
        self,
        dt: float,
        vehicles: list[Vehicle],
        traffic_lights: TrafficLightController,
    ) -> None:
        waiting = False
        if traffic_lights.enabled:
            # Tryb Z SYGNALIZACJĄ: czekaj na krawężniku na zielone, potem przejdź płynnie przez całą jezdnię
            at_curb = (
                (H_ROAD_TOP - 16.0 <= self.y <= H_ROAD_TOP - 5.0)
                if self.direction == 1
                else (H_ROAD_BOTTOM + 5.0 <= self.y <= H_ROAD_BOTTOM + 16.0)
            )
            if at_curb:
                target_upper = self.direction == 1
                if not traffic_lights.can_pedestrian_enter():
                    waiting = True
                elif not can_pedestrian_enter_carriageway(self, target_upper=target_upper, vehicles=vehicles):
                    waiting = True

            self.is_moving = not waiting
            if self.is_moving:
                on_road = H_ROAD_TOP - 4.0 < self.y < H_ROAD_BOTTOM + 4.0
                hurry = 1.38 if (on_road and traffic_lights.get_pedestrian_signal() != "GREEN") else 1.0
                self.y += self.direction * self.speed * hurry * dt
                self._advance_animation(dt * hurry)
            else:
                self.frame_idx = 0
        else:
            # Tryb BEZ SYGNALIZACJI: sprawdzaj bezpieczeństwo przy krawężniku i na środkowej linii
            if self.direction == 1:
                if H_ROAD_TOP - 16.0 <= self.y <= H_ROAD_TOP - 5.0:
                    if not can_pedestrian_enter_carriageway(self, target_upper=True, vehicles=vehicles):
                        waiting = True
                elif H_ROAD_MID - 12.0 <= self.y <= H_ROAD_MID - 2.0:
                    if not can_pedestrian_enter_carriageway(self, target_upper=False, vehicles=vehicles):
                        waiting = True
            else:
                if H_ROAD_BOTTOM + 5.0 <= self.y <= H_ROAD_BOTTOM + 16.0:
                    if not can_pedestrian_enter_carriageway(self, target_upper=False, vehicles=vehicles):
                        waiting = True
                elif H_ROAD_MID + 2.0 <= self.y <= H_ROAD_MID + 12.0:
                    if not can_pedestrian_enter_carriageway(self, target_upper=True, vehicles=vehicles):
                        waiting = True

            self.is_moving = not waiting
            if self.is_moving:
                self.y += self.direction * self.speed * dt
                self._advance_animation(dt)
            else:
                self.frame_idx = 0

    def _update_side_crosswalk(
        self,
        dt: float,
        vehicles: list[Vehicle],
        traffic_lights: TrafficLightController,
    ) -> None:
        waiting = False
        at_curb = (
            (V_ROAD_LEFT - 14.0 <= self.x <= V_ROAD_LEFT - 4.0)
            if self.direction == 1
            else (V_ROAD_RIGHT + 4.0 <= self.x <= V_ROAD_RIGHT + 14.0)
        )

        if at_curb:
            if traffic_lights.enabled and not traffic_lights.can_pedestrian_enter():
                waiting = True
            elif not can_pedestrian_enter_side_crosswalk(self.crosswalk, vehicles):
                waiting = True

        self.is_moving = not waiting
        if self.is_moving:
            on_road = V_ROAD_LEFT - 4.0 < self.x < V_ROAD_RIGHT + 4.0
            hurry = (
                1.30
                if (traffic_lights.enabled and on_road and traffic_lights.get_pedestrian_signal() != "GREEN")
                else 1.0
            )
            self.x += self.direction * self.speed * hurry * dt
            self._advance_animation(dt * hurry)
        else:
            self.frame_idx = 0

    def _advance_animation(self, dt: float) -> None:
        self.anim_timer += dt
        if self.anim_timer >= 0.14:
            self.anim_timer = 0.0
            self.frame_idx = (self.frame_idx + 1) % len(self.frames)

    def draw(self, surface: pygame.Surface) -> None:
        shadow = pygame.Surface((16, 16), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 70), (0, 0, 16, 16))
        surface.blit(shadow, shadow.get_rect(center=(int(self.x) + 3, int(self.y) + 4)))

        frame = self.frames[self.frame_idx]
        if self.crosswalk == "main":
            if self.direction == -1:
                frame = pygame.transform.flip(frame, False, True)
        else:
            frame = pygame.transform.rotate(frame, 90 if self.direction == 1 else -90)

        rect = frame.get_rect(center=(int(self.x), int(self.y)))
        surface.blit(frame, rect)

    def is_offscreen(self) -> bool:
        if self.crosswalk == "main":
            return self.y > H_ROAD_BOTTOM + 30 if self.direction == 1 else self.y < H_ROAD_TOP - 30
        return self.x > V_ROAD_RIGHT + 30 if self.direction == 1 else self.x < V_ROAD_LEFT - 30