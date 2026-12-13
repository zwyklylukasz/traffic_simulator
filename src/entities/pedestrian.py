from __future__ import annotations
import math
import random
from typing import TYPE_CHECKING
import pygame
from src.config import (
    H_ROAD_TOP,
    H_ROAD_MID,
    H_ROAD_BOTTOM,
    V_ROAD_LEFT,
    V_ROAD_RIGHT,
    PEDESTRIAN_SPEED,
)
from src.core.sidewalk_graph import build_stroll_route, build_crosswalk_route
from src.ui.sprites import load_or_create_pedestrian_frames, PEDESTRIAN_JACKETS
from src.core.collision import (
    can_pedestrian_enter_carriageway,
    can_pedestrian_enter_side_crosswalk,
)

if TYPE_CHECKING:
    from src.entities.vehicle import Vehicle
    from src.core.traffic_lights import TrafficLightController


class Pedestrian:
    def __init__(self, mode: str = "stroll") -> None:
        """mode: 'stroll' (spacer od krawędzi mapy) | 'main' | 'north' | 'south'."""
        if mode == "stroll":
            raw_segments = build_stroll_route()
        else:
            raw_segments = build_crosswalk_route(mode)

        # Delikatne przesunięcie na chodniku/zebrze, żeby piesi nie chodzili dokładnie po jednej linii
        off_x = random.uniform(-4.5, 4.5)
        off_y = random.uniform(-4.5, 4.5)
        self.segments: list[tuple[tuple[float, float], tuple[float, float], str | None]] = [
            ((p0[0] + off_x, p0[1] + off_y), (p1[0] + off_x, p1[1] + off_y), cw)
            for p0, p1, cw in raw_segments
        ]
        self.seg_idx: int = 0
        self.finished: bool = False

        start_pt = self.segments[0][0]
        self.x: float = start_pt[0]
        self.y: float = start_pt[1]
        self.speed: float = PEDESTRIAN_SPEED + random.uniform(-5.0, 8.0)

        # Aktywne przejście (None podczas zwykłego spaceru po chodniku)
        self.crosswalk: str | None = None
        self.direction: int = 1
        self.facing_angle: float = 0.0
        self._sync_segment_state()

        self.frames = load_or_create_pedestrian_frames(random.randrange(len(PEDESTRIAN_JACKETS)))
        self.frame_idx: int = 0
        self.anim_timer: float = 0.0
        self.is_moving: bool = True

    def _sync_segment_state(self) -> None:
        if self.seg_idx >= len(self.segments):
            self.finished = True
            self.crosswalk = None
            return

        p0, p1, cw = self.segments[self.seg_idx]
        self.crosswalk = cw
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]

        if cw == "main":
            self.direction = 1 if dy >= 0 else -1
        elif cw in ("north", "south"):
            self.direction = 1 if dx >= 0 else -1
        else:
            self.direction = 1 if (dx + dy) >= 0 else -1

        if abs(dx) > 1e-4 or abs(dy) > 1e-4:
            self.facing_angle = math.degrees(math.atan2(dx, dy))

    def _is_at_crosswalk_curb(self) -> bool:
        if self.crosswalk == "main":
            if self.direction == 1:
                return H_ROAD_TOP - 18.0 <= self.y <= H_ROAD_TOP - 5.0
            return H_ROAD_BOTTOM + 5.0 <= self.y <= H_ROAD_BOTTOM + 18.0
        if self.crosswalk in ("north", "south"):
            if self.direction == 1:
                return V_ROAD_LEFT - 18.0 <= self.x <= V_ROAD_LEFT - 5.0
            return V_ROAD_RIGHT + 5.0 <= self.x <= V_ROAD_RIGHT + 18.0
        return False

    def is_waiting_for_signal(self) -> bool:
        """Zgłasza zapotrzebowanie na zielone światło tylko gdy pieszy stoi przed zebrą."""
        return self.crosswalk is not None and self._is_at_crosswalk_curb()

    def update(
        self,
        dt: float,
        vehicles: list[Vehicle],
        traffic_lights: TrafficLightController,
    ) -> None:
        if self.finished:
            return

        waiting = False
        hurry = 1.0

        if self.crosswalk == "main":
            at_curb = self._is_at_crosswalk_curb()
            if traffic_lights.enabled:
                if at_curb:
                    target_upper = self.direction == 1
                    if not traffic_lights.can_pedestrian_enter():
                        waiting = True
                    elif not can_pedestrian_enter_carriageway(self, target_upper=target_upper, vehicles=vehicles):
                        waiting = True
                elif H_ROAD_TOP - 4.0 < self.y < H_ROAD_BOTTOM + 4.0:
                    if traffic_lights.get_pedestrian_signal() != "GREEN":
                        hurry = 1.38
            else:
                if at_curb:
                    target_upper = self.direction == 1
                    if not can_pedestrian_enter_carriageway(self, target_upper=target_upper, vehicles=vehicles):
                        waiting = True
                elif self.direction == 1 and (H_ROAD_MID - 12.0 <= self.y <= H_ROAD_MID - 2.0):
                    if not can_pedestrian_enter_carriageway(self, target_upper=False, vehicles=vehicles):
                        waiting = True
                elif self.direction == -1 and (H_ROAD_MID + 2.0 <= self.y <= H_ROAD_MID + 12.0):
                    if not can_pedestrian_enter_carriageway(self, target_upper=True, vehicles=vehicles):
                        waiting = True

        elif self.crosswalk in ("north", "south"):
            at_curb = self._is_at_crosswalk_curb()
            if at_curb:
                if traffic_lights.enabled and not traffic_lights.can_pedestrian_enter():
                    waiting = True
                elif not can_pedestrian_enter_side_crosswalk(self.crosswalk, vehicles):
                    waiting = True
            elif traffic_lights.enabled and (V_ROAD_LEFT - 4.0 < self.x < V_ROAD_RIGHT + 4.0):
                if traffic_lights.get_pedestrian_signal() != "GREEN":
                    hurry = 1.32

        self.is_moving = not waiting
        if not self.is_moving:
            self.frame_idx = 0
            return

        # Przesunięcie wzdłuż bieżącego odcinka trasy
        move_dist = self.speed * hurry * dt
        while move_dist > 0.0 and not self.finished:
            _, target, _ = self.segments[self.seg_idx]
            dx = target[0] - self.x
            dy = target[1] - self.y
            dist = math.hypot(dx, dy)

            if dist <= 1e-4:
                self.seg_idx += 1
                self._sync_segment_state()
                continue

            self.facing_angle = math.degrees(math.atan2(dx, dy))
            if move_dist >= dist:
                self.x, self.y = target
                move_dist -= dist
                self.seg_idx += 1
                self._sync_segment_state()
                # Po wejściu na krawężnik przejścia zatrzymaj pętlę w tej klatce, by sprawdzić światła/auta
                if self.crosswalk is not None:
                    break
            else:
                self.x += (dx / dist) * move_dist
                self.y += (dy / dist) * move_dist
                move_dist = 0.0

        self.anim_timer += dt * hurry
        if self.anim_timer >= 0.14:
            self.anim_timer = 0.0
            self.frame_idx = (self.frame_idx + 1) % len(self.frames)

    def draw(self, surface: pygame.Surface) -> None:
        shadow = pygame.Surface((16, 16), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 70), (0, 0, 16, 16))
        surface.blit(shadow, shadow.get_rect(center=(int(self.x) + 3, int(self.y) + 4)))

        frame = pygame.transform.rotate(self.frames[self.frame_idx], self.facing_angle)
        rect = frame.get_rect(center=(int(self.x), int(self.y)))
        surface.blit(frame, rect)

    def is_offscreen(self) -> bool:
        return self.finished