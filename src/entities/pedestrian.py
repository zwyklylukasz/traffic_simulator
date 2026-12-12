from __future__ import annotations
import random
from typing import TYPE_CHECKING
import pygame
from src.config import (
    CROSSWALK_CENTER_X,
    H_ROAD_TOP,
    H_ROAD_MID,
    H_ROAD_BOTTOM,
    PEDESTRIAN_SPEED,
)
from src.ui.sprites import load_or_create_pedestrian_frames
from src.core.collision import can_pedestrian_enter_carriageway

if TYPE_CHECKING:
    from src.entities.vehicle import Vehicle


class Pedestrian:
    def __init__(self, direction: int | None = None) -> None:
        # direction: +1 (z góry na dół), -1 (z dołu na górę)
        self.direction = direction if direction in (-1, 1) else random.choice((-1, 1))
        self.x = float(CROSSWALK_CENTER_X + random.randint(-20, 20))
        self.y = float(H_ROAD_TOP - 26) if self.direction == 1 else float(H_ROAD_BOTTOM + 26)
        self.speed = PEDESTRIAN_SPEED + random.uniform(-6.0, 6.0)

        self.frames = load_or_create_pedestrian_frames()
        self.frame_idx = 0
        self.anim_timer = 0.0
        self.is_moving = True

    def update(self, dt: float, vehicles: list[Vehicle]) -> None:
        # Sprawdzenie bezpieczeństwa przed wejściem na pierwszą jezdnię lub przekroczeniem linii środkowej
        waiting = False
        if self.direction == 1:
            if H_ROAD_TOP - 20 <= self.y <= H_ROAD_TOP - 8:
                if not can_pedestrian_enter_carriageway(self, target_upper=True, vehicles=vehicles):
                    waiting = True
            elif H_ROAD_MID - 12 <= self.y <= H_ROAD_MID - 2:
                if not can_pedestrian_enter_carriageway(self, target_upper=False, vehicles=vehicles):
                    waiting = True
        else:
            if H_ROAD_BOTTOM + 8 <= self.y <= H_ROAD_BOTTOM + 20:
                if not can_pedestrian_enter_carriageway(self, target_upper=False, vehicles=vehicles):
                    waiting = True
            elif H_ROAD_MID + 2 <= self.y <= H_ROAD_MID + 12:
                if not can_pedestrian_enter_carriageway(self, target_upper=True, vehicles=vehicles):
                    waiting = True

        self.is_moving = not waiting
        if self.is_moving:
            self.y += self.direction * self.speed * dt
            self.anim_timer += dt
            if self.anim_timer >= 0.14:
                self.anim_timer = 0.0
                self.frame_idx = (self.frame_idx + 1) % len(self.frames)
        else:
            self.frame_idx = 0

    def draw(self, surface: pygame.Surface) -> None:
        frame = self.frames[self.frame_idx]
        if self.direction == -1:
            frame = pygame.transform.flip(frame, False, True)
        rect = frame.get_rect(center=(int(self.x), int(self.y)))
        surface.blit(frame, rect)

    def is_offscreen(self) -> bool:
        if self.direction == 1:
            return self.y > H_ROAD_BOTTOM + 36
        return self.y < H_ROAD_TOP - 36