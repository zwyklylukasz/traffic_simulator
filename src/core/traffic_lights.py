import pygame
from src.config import (
    H_ROAD_TOP,
    H_ROAD_BOTTOM,
    V_ROAD_LEFT,
    V_ROAD_RIGHT,
    NORTH_CROSSWALK_Y_START,
    SOUTH_CROSSWALK_Y_END,
)


class TrafficLightController:
    # (nazwa, czas_s, stan_górnej_jezdni, stan_dolnej_jezdni, stan_pieszych_bocznych)
    PHASES: list[tuple[str, float, str, str, str]] = [
        ("WEST_PREP", 0.8, "RED_YELLOW", "RED", "RED"),
        ("WEST_GREEN", 7.0, "GREEN", "RED", "RED"),
        ("WEST_YELLOW", 1.6, "YELLOW", "RED", "RED"),
        ("CLEAR_W", 1.8, "RED", "RED", "RED"),
        ("EAST_PREP", 0.8, "RED", "RED_YELLOW", "RED"),
        ("EAST_GREEN", 7.0, "RED", "GREEN", "RED"),
        ("EAST_YELLOW", 1.6, "RED", "YELLOW", "RED"),
        ("CLEAR_E", 1.8, "RED", "RED", "RED"),
        ("PED_GREEN", 5.0, "RED", "RED", "GREEN"),
        ("PED_BLINK", 2.0, "RED", "RED", "BLINK_GREEN"),
        ("CLEAR_P", 1.4, "RED", "RED", "RED"),
    ]

    def __init__(self) -> None:
        self.phase_idx: int = 1  # Start od razu w WEST_GREEN
        self.phase_timer: float = 0.0
        self.elapsed: float = 0.0

    def update(self, dt: float) -> None:
        self.elapsed += dt
        self.phase_timer += dt
        duration = self.PHASES[self.phase_idx][1]
        if self.phase_timer >= duration:
            self.phase_timer -= duration
            self.phase_idx = (self.phase_idx + 1) % len(self.PHASES)

    def get_vehicle_signal(self, direction: int) -> str:
        """direction = -1 (górna jezdnia / zachód), +1 (dolna jezdnia / wschód)."""
        phase = self.PHASES[self.phase_idx]
        return phase[2] if direction == -1 else phase[3]

    def get_side_pedestrian_signal(self) -> str:
        return self.PHASES[self.phase_idx][4]

    def can_side_pedestrian_enter(self) -> bool:
        """Pieszy wchodzi na jezdnię tylko na stałym zielonym (na migającym już nie wchodzi)."""
        return self.get_side_pedestrian_signal() == "GREEN"

    def status_label(self) -> str:
        name = self.PHASES[self.phase_idx][0]
        if name.startswith("WEST"):
            return "TOP (W)"
        if name.startswith("EAST"):
            return "BOTTOM (E)"
        if name.startswith("PED"):
            return "SIDE PED"
        return "CLEAR"

    def draw(self, surface: pygame.Surface) -> None:
        west_state = self.get_vehicle_signal(-1)
        east_state = self.get_vehicle_signal(1)
        ped_state = self.get_side_pedestrian_signal()
        blink_on = int(self.elapsed * 4.5) % 2 == 0

        # Sygnalizatory samochodowe przy liniach zatrzymania (narożniki NE i SW)
        self._draw_vehicle_signal(surface, V_ROAD_RIGHT + 28, H_ROAD_TOP - 14, west_state)
        self._draw_vehicle_signal(surface, V_ROAD_LEFT - 28, H_ROAD_BOTTOM + 14, east_state)

        # Sygnalizatory dla pieszych przy obu końcach przejścia północnego i południowego
        for px in (V_ROAD_LEFT - 12, V_ROAD_RIGHT + 12):
            self._draw_pedestrian_signal(surface, px, NORTH_CROSSWALK_Y_START - 14, ped_state, blink_on)
            self._draw_pedestrian_signal(surface, px, SOUTH_CROSSWALK_Y_END + 14, ped_state, blink_on)

    def _draw_vehicle_signal(self, surface: pygame.Surface, cx: int, cy: int, state: str) -> None:
        box = pygame.Rect(cx - 22, cy - 9, 44, 18)
        # Cień obudowy
        shadow = pygame.Surface((box.w + 4, box.h + 4), pygame.SRCALPHA)
        pygame.draw.rect(shadow, (0, 0, 0, 80), shadow.get_rect(), border_radius=5)
        surface.blit(shadow, (box.x + 2, box.y + 3))

        # Obudowa
        pygame.draw.rect(surface, (28, 32, 38), box, border_radius=4)
        pygame.draw.rect(surface, (95, 102, 114), box, 1, border_radius=4)

        lenses = [
            (cx - 13, cy, state in ("RED", "RED_YELLOW"), (245, 58, 52), (72, 26, 26)),
            (cx, cy, state in ("YELLOW", "RED_YELLOW"), (252, 200, 38), (74, 62, 24)),
            (cx + 13, cy, state == "GREEN", (56, 224, 108), (24, 66, 36)),
        ]
        for lx, ly, active, on_col, off_col in lenses:
            if active:
                self._draw_glow(surface, lx, ly, on_col, radius=11)
                pygame.draw.circle(surface, on_col, (lx, ly), 4)
            else:
                pygame.draw.circle(surface, off_col, (lx, ly), 4)

    def _draw_pedestrian_signal(
        self,
        surface: pygame.Surface,
        cx: int,
        cy: int,
        state: str,
        blink_on: bool,
    ) -> None:
        box = pygame.Rect(cx - 7, cy - 12, 14, 24)
        pygame.draw.rect(surface, (28, 32, 38), box, border_radius=3)
        pygame.draw.rect(surface, (95, 102, 114), box, 1, border_radius=3)

        red_on = state == "RED"
        green_on = state == "GREEN" or (state == "BLINK_GREEN" and blink_on)

        if red_on:
            self._draw_glow(surface, cx, cy - 5, (245, 58, 52), radius=9)
            pygame.draw.circle(surface, (245, 58, 52), (cx, cy - 5), 3)
        else:
            pygame.draw.circle(surface, (72, 26, 26), (cx, cy - 5), 3)

        if green_on:
            self._draw_glow(surface, cx, cy + 5, (56, 224, 108), radius=9)
            pygame.draw.circle(surface, (56, 224, 108), (cx, cy + 5), 3)
        else:
            pygame.draw.circle(surface, (24, 66, 36), (cx, cy + 5), 3)

    @staticmethod
    def _draw_glow(surface: pygame.Surface, x: int, y: int, color: tuple[int, int, int], radius: int) -> None:
        glow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*color, 55), (radius, radius), radius)
        pygame.draw.circle(glow, (*color, 110), (radius, radius), radius // 2)
        surface.blit(glow, (x - radius, y - radius))