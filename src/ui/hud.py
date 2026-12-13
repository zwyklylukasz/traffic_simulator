from collections.abc import Callable
import pygame
from src.config import WIDTH, HEIGHT
from src.ui.button import Button
from src.core.simulation import Simulation


class HUD:
    def __init__(self, simulation: Simulation, on_exit: Callable[[], None]) -> None:
        self.simulation = simulation
        self.font = pygame.font.SysFont("segoeui", 14, bold=True)
        self.small_font = pygame.font.SysFont("segoeui", 13, bold=True)
        self.section_font = pygame.font.SysFont("segoeui", 12, bold=True)

        self.menu_open: bool = True

        self.control_panel = pygame.Rect(16, 16, 224, 46)
        self.status_panel = pygame.Rect(500, HEIGHT - 46, 634, 32)
        self.menu_panel = pygame.Rect(WIDTH - 284, 62, 268, 516)

        self.btn_start = Button(
            pygame.Rect(24, 24, 100, 30),
            "Start",
            simulation.start,
            active_color=(110, 212, 134),
        )
        self.btn_stop = Button(
            pygame.Rect(132, 24, 100, 30),
            "Stop",
            simulation.stop,
            active_color=(228, 114, 114),
        )
        self.btn_menu_toggle = Button(
            pygame.Rect(WIDTH - 146, 16, 130, 38),
            "Close [M]",
            self.toggle_menu,
            base_color=(42, 54, 68),
            hover_color=(62, 78, 98),
        )
        self.btn_exit = Button(
            pygame.Rect(WIDTH - 130, HEIGHT - 50, 114, 36),
            "Exit",
            on_exit,
            base_color=(135, 52, 56),
            hover_color=(168, 66, 70),
        )

        self.always_visible_buttons: list[Button] = [
            self.btn_start,
            self.btn_stop,
            self.btn_menu_toggle,
            self.btn_exit,
        ]

        self.menu_buttons: list[Button] = []
        self.car_auto_buttons: dict[str, Button] = {}
        self.ped_auto_buttons: dict[str, Button] = {}
        self.btn_lights_toggle: Button
        self._build_menu_buttons()

    def _build_menu_buttons(self) -> None:
        x0 = self.menu_panel.x + 12
        levels = [("off", "Off"), ("low", "Low"), ("medium", "Med"), ("high", "High")]

        # 1. Auto Traffic — Samochody
        for idx, (key, label) in enumerate(levels):
            color = (165, 175, 188) if key == "off" else (110, 206, 146)
            btn = Button(
                pygame.Rect(x0 + idx * 62, 108, 58, 26),
                label,
                lambda lv=key: self.simulation.set_car_auto_level(lv),
                active_color=color,
            )
            self.car_auto_buttons[key] = btn
            self.menu_buttons.append(btn)

        # 2. Auto Traffic — Piesi
        for idx, (key, label) in enumerate(levels):
            color = (165, 175, 188) if key == "off" else (110, 186, 232)
            btn = Button(
                pygame.Rect(x0 + idx * 62, 160, 58, 26),
                label,
                lambda lv=key: self.simulation.set_ped_auto_level(lv),
                active_color=color,
            )
            self.ped_auto_buttons[key] = btn
            self.menu_buttons.append(btn)

        # 3. Przełącznik sygnalizacji świetlnej
        self.btn_lights_toggle = Button(
            pygame.Rect(x0, 196, 244, 28),
            "Traffic Lights: ON  [L]",
            self.simulation.toggle_traffic_lights,
            active_color=(110, 206, 146),
            base_color=(165, 128, 52),
            hover_color=(190, 148, 62),
        )
        self.menu_buttons.append(self.btn_lights_toggle)

        # 4. Manual Spawn — 4 kierunki wlotowe
        car_specs = [("slow", "Semi"), ("average", "SUV"), ("fast", "Sport")]
        spawn_rows = [
            ("top", 282),
            ("bottom", 334),
            ("north", 386),
            ("south", 438),
        ]
        for side, row_y in spawn_rows:
            for idx, (v_type, label) in enumerate(car_specs):
                self.menu_buttons.append(
                    Button(
                        pygame.Rect(x0 + idx * 83, row_y, 78, 26),
                        label,
                        lambda s=side, vt=v_type: self.simulation.spawn_vehicle(s, vt),
                    )
                )

        # 5. Manual Spawn — Piesi
        ped_buttons = [
            ("Stroll", self.simulation.spawn_strolling_pedestrian),
            ("Main CW", self.simulation.spawn_pedestrian),
            ("Side CW", self.simulation.spawn_side_pedestrian),
        ]
        for idx, (label, cb) in enumerate(ped_buttons):
            self.menu_buttons.append(
                Button(
                    pygame.Rect(x0 + idx * 83, 490, 78, 28),
                    label,
                    cb,
                )
            )

        # 6. Czyszczenie planszy
        self.menu_buttons.append(
            Button(
                pygame.Rect(x0, 538, 244, 28),
                "Clear All Entities",
                self.simulation.clear_all,
                base_color=(88, 56, 60),
                hover_color=(122, 70, 74),
            )
        )

    def toggle_menu(self) -> None:
        self.menu_open = not self.menu_open
        self.btn_menu_toggle.text = "Close [M]" if self.menu_open else "Menu [M]"

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_m, pygame.K_TAB):
                self.toggle_menu()
                return
            if event.key == pygame.K_SPACE:
                self.simulation.toggle_running()
                return
            if event.key == pygame.K_l:
                self.simulation.toggle_traffic_lights()
                return

        for btn in self.always_visible_buttons:
            btn.handle_event(event)

        if self.menu_open:
            for btn in self.menu_buttons:
                btn.handle_event(event)

    def draw(self, surface: pygame.Surface) -> None:
        self.btn_start.is_active = self.simulation.is_running
        self.btn_stop.is_active = not self.simulation.is_running

        lights_on = self.simulation.traffic_lights.enabled
        self.btn_lights_toggle.is_active = lights_on
        self.btn_lights_toggle.text = "Traffic Lights: ON  [L]" if lights_on else "Traffic Lights: OFF [L]"

        for key, btn in self.car_auto_buttons.items():
            btn.is_active = self.simulation.spawner.car_level == key
        for key, btn in self.ped_auto_buttons.items():
            btn.is_active = self.simulation.spawner.ped_level == key

        self._draw_panel(surface, self.control_panel)
        self._draw_panel(surface, self.status_panel)

        for btn in self.always_visible_buttons:
            btn.draw(surface, self.font)

        if self.menu_open:
            self._draw_panel(surface, self.menu_panel, alpha=216)
            self._draw_menu_labels(surface)
            for btn in self.menu_buttons:
                btn.draw(surface, self.small_font)

        state_str = "RUN" if self.simulation.is_running else "PAUSE"
        light_str = self.simulation.traffic_lights.status_label()
        car_auto = self.simulation.spawner.car_level.upper()
        ped_auto = self.simulation.spawner.ped_level.upper()
        info = (
            f"{state_str}  |  Lights: {light_str}  |  Auto C:{car_auto} P:{ped_auto}  |  "
            f"Cars: {len(self.simulation.vehicles)}  |  Ped: {len(self.simulation.pedestrians)}"
        )
        text_surf = self.small_font.render(info, True, (226, 234, 242))
        surface.blit(text_surf, (self.status_panel.x + 14, self.status_panel.y + 7))

    def _draw_menu_labels(self, surface: pygame.Surface) -> None:
        x0 = self.menu_panel.x + 12
        x1 = self.menu_panel.right - 12

        self._blit_text(surface, self.section_font, "AUTO TRAFFIC", (x0, 72), (150, 210, 175))
        self._blit_text(surface, self.small_font, "Cars intensity:", (x0, 90), (215, 222, 230))
        self._blit_text(surface, self.small_font, "Pedestrians intensity:", (x0, 142), (215, 222, 230))

        pygame.draw.line(surface, (85, 98, 114), (x0, 234), (x1, 234), 1)

        self._blit_text(surface, self.section_font, "MANUAL SPAWN", (x0, 244), (160, 195, 230))
        self._blit_text(surface, self.small_font, "Top road (westbound):", (x0, 264), (215, 222, 230))
        self._blit_text(surface, self.small_font, "Bottom road (eastbound):", (x0, 316), (215, 222, 230))
        self._blit_text(surface, self.small_font, "North road (southbound):", (x0, 368), (215, 222, 230))
        self._blit_text(surface, self.small_font, "South road (northbound):", (x0, 420), (215, 222, 230))
        self._blit_text(surface, self.small_font, "Pedestrians:", (x0, 472), (215, 222, 230))

        pygame.draw.line(surface, (85, 98, 114), (x0, 528), (x1, 528), 1)

    @staticmethod
    def _draw_panel(surface: pygame.Surface, rect: pygame.Rect, alpha: int = 198) -> None:
        card = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(card, (20, 26, 34, alpha), card.get_rect(), border_radius=8)
        pygame.draw.rect(card, (105, 120, 138, 130), card.get_rect(), 1, border_radius=8)
        surface.blit(card, rect.topleft)

    @staticmethod
    def _blit_text(
        surface: pygame.Surface,
        font: pygame.font.Font,
        text: str,
        pos: tuple[int, int],
        color: tuple[int, int, int],
    ) -> None:
        surface.blit(font.render(text, True, color), pos)