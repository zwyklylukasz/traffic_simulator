import pygame
from src.config import (
    H_ROAD_TOP,
    H_ROAD_BOTTOM,
    V_ROAD_LEFT,
    V_ROAD_RIGHT,
    CROSSWALK_X_END,
    INTERSECTION_STOP_WEST,
    INTERSECTION_STOP_NORTH,
    INTERSECTION_STOP_SOUTH,
    NORTH_CROSSWALK_CENTER_Y,
    SOUTH_CROSSWALK_CENTER_Y,
)


class TrafficLightController:
    # Kolejność grup w cyklu
    GROUP_ORDER = ["west", "east", "north", "south", "ped"]

    # Kroki wewnątrz każdej grupy: (podfaza, czas_s, sygnał_aktywnej_grupy)
    VEHICLE_STEPS: list[tuple[str, float, str]] = [
        ("PREP", 0.7, "RED_YELLOW"),
        ("GREEN", 7.0, "GREEN"),
        ("YELLOW", 1.4, "YELLOW"),
        ("CLEAR", 1.3, "RED"),
    ]
    SIDE_VEHICLE_STEPS: list[tuple[str, float, str]] = [
        ("PREP", 0.7, "RED_YELLOW"),
        ("GREEN", 5.5, "GREEN"),
        ("YELLOW", 1.4, "YELLOW"),
        ("CLEAR", 1.4, "RED"),
    ]
    PED_STEPS: list[tuple[str, float, str]] = [
        ("GREEN", 5.0, "GREEN"),
        ("BLINK", 2.5, "BLINK_GREEN"),
        ("CLEAR", 1.4, "RED"),
    ]

    def __init__(self) -> None:
        self.enabled: bool = True
        self.active_group: str = "west"
        self.step_idx: int = 1  # Start od razu na GREEN
        self.step_timer: float = 0.0
        self.elapsed: float = 0.0

    def toggle(self) -> None:
        self.set_enabled(not self.enabled)

    def set_enabled(self, enabled: bool) -> None:
        if self.enabled == enabled:
            return
        self.enabled = enabled
        if self.enabled:
            self.active_group = "west"
            self.step_idx = 0
            self.step_timer = 0.0

    def _steps_for(self, group: str) -> list[tuple[str, float, str]]:
        if group == "ped":
            return self.PED_STEPS
        if group in ("north", "south"):
            return self.SIDE_VEHICLE_STEPS
        return self.VEHICLE_STEPS

    def update(self, dt: float, demand: dict[str, bool] | None = None) -> None:
        self.elapsed += dt
        if not self.enabled:
            return

        demand = demand or {}
        steps = self._steps_for(self.active_group)
        step_name, duration, _ = steps[self.step_idx]
        self.step_timer += dt

        # Jeśli aktywna grupa jest na zielonym i pusta, a inna grupa czeka — skróć fazę po 2.5 s
        other_waiting = any(v for k, v in demand.items() if k != self.active_group)
        if step_name == "GREEN" and not demand.get(self.active_group, False) and other_waiting and self.step_timer >= 2.5:
            self.step_timer = duration

        if self.step_timer >= duration:
            self.step_timer -= duration
            self.step_idx += 1
            if self.step_idx >= len(steps):
                self.step_idx = 0
                self.active_group = self._pick_next_group(demand)

    def _pick_next_group(self, demand: dict[str, bool]) -> str:
        cur = self.GROUP_ORDER.index(self.active_group)
        # Szukaj kolejnej grupy z aktywnym zapotrzebowaniem
        for offset in range(1, len(self.GROUP_ORDER) + 1):
            candidate = self.GROUP_ORDER[(cur + offset) % len(self.GROUP_ORDER)]
            if demand.get(candidate, False):
                return candidate
        # Brak ruchu na mapie — przełączaj naprzemiennie główne kierunki
        return "east" if self.active_group == "west" else "west"

    def get_vehicle_signal(self, direction_key: int | str) -> str:
        """Akceptuje -1/'west', +1/'east', 'north' lub 'south'."""
        if not self.enabled:
            return "OFF"
        key_map = {-1: "west", 1: "east", "west": "west", "east": "east", "north": "north", "south": "south"}
        group = key_map[direction_key]
        if self.active_group != group:
            return "RED"
        return self._steps_for(group)[self.step_idx][2]

    def get_pedestrian_signal(self) -> str:
        if not self.enabled:
            return "OFF"
        if self.active_group != "ped":
            return "RED"
        return self.PED_STEPS[self.step_idx][2]

    def can_pedestrian_enter(self) -> bool:
        if not self.enabled:
            return True
        return self.get_pedestrian_signal() == "GREEN"

    def status_label(self) -> str:
        if not self.enabled:
            return "OFF (YIELD)"
        if self._steps_for(self.active_group)[self.step_idx][0] == "CLEAR":
            return "CLEAR"
        labels = {
            "west": "TOP (W)",
            "east": "BOTTOM (E)",
            "north": "NORTH (S)",
            "south": "SOUTH (N)",
            "ped": "PEDESTRIANS",
        }
        return labels[self.active_group]

    def draw(self, surface: pygame.Surface) -> None:
        west_state = self.get_vehicle_signal("west")
        east_state = self.get_vehicle_signal("east")
        north_state = self.get_vehicle_signal("north")
        south_state = self.get_vehicle_signal("south")
        ped_state = self.get_pedestrian_signal()

        blink_on = int(self.elapsed * 3.2) % 2 == 0
        ped_blink_on = int(self.elapsed * 4.5) % 2 == 0

        # Sygnalizatory głównej jezdni — na skraju pasa zieleni (poza chodnikiem)
        self._draw_vehicle_signal(surface, INTERSECTION_STOP_WEST + 26, H_ROAD_TOP - 34, west_state, blink_on, vertical=False)
        self._draw_vehicle_signal(surface, V_ROAD_LEFT - 68, H_ROAD_BOTTOM + 33, east_state, blink_on, vertical=False)

        # Sygnalizatory bocznych ulic — na skraju pasa zieleni (poza chodnikiem)
        self._draw_vehicle_signal(surface, V_ROAD_LEFT - 34, INTERSECTION_STOP_NORTH - 24, north_state, blink_on, vertical=True)
        self._draw_vehicle_signal(surface, V_ROAD_RIGHT + 34, INTERSECTION_STOP_SOUTH + 24, south_state, blink_on, vertical=True)

        # Sygnalizatory dla pieszych — boczne przejścia (odsunięte poza chodnik na pas zieleni)
        for px in (V_ROAD_LEFT - 34, V_ROAD_RIGHT + 34):
            self._draw_pedestrian_signal(surface, px, NORTH_CROSSWALK_CENTER_Y, ped_state, ped_blink_on)
            self._draw_pedestrian_signal(surface, px, SOUTH_CROSSWALK_CENTER_Y, ped_state, ped_blink_on)

        # Sygnalizatory dla pieszych — główne przejście (poza poziomym chodnikiem)
        east_ped_x = CROSSWALK_X_END + 10
        self._draw_pedestrian_signal(surface, east_ped_x, H_ROAD_TOP - 36, ped_state, ped_blink_on)
        self._draw_pedestrian_signal(surface, east_ped_x, H_ROAD_BOTTOM + 36, ped_state, ped_blink_on)

    def _draw_vehicle_signal(
        self,
        surface: pygame.Surface,
        cx: int,
        cy: int,
        state: str,
        blink_on: bool,
        vertical: bool = False,
    ) -> None:
        box = pygame.Rect(cx - 9, cy - 22, 18, 44) if vertical else pygame.Rect(cx - 22, cy - 9, 44, 18)
        shadow = pygame.Surface((box.w + 4, box.h + 4), pygame.SRCALPHA)
        pygame.draw.rect(shadow, (0, 0, 0, 80), shadow.get_rect(), border_radius=5)
        surface.blit(shadow, (box.x + 2, box.y + 3))

        pygame.draw.rect(surface, (28, 32, 38), box, border_radius=4)
        pygame.draw.rect(surface, (95, 102, 114), box, 1, border_radius=4)

        red_on = state in ("RED", "RED_YELLOW")
        yellow_on = state in ("YELLOW", "RED_YELLOW") or (state == "OFF" and blink_on)
        green_on = state == "GREEN"

        if vertical:
            positions = [(cx, cy - 13), (cx, cy), (cx, cy + 13)]
        else:
            positions = [(cx - 13, cy), (cx, cy), (cx + 13, cy)]

        lenses = [
            (*positions[0], red_on, (245, 58, 52), (72, 26, 26)),
            (*positions[1], yellow_on, (252, 200, 38), (74, 62, 24)),
            (*positions[2], green_on, (56, 224, 108), (24, 66, 36)),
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