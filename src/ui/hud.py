from collections.abc import Callable
import pygame
from src.config import WIDTH, HEIGHT
from src.ui.button import Button
from src.core.simulation import Simulation


class HUD:
    def __init__(self, simulation: Simulation, on_exit: Callable[[], None]) -> None:
        self.simulation = simulation
        self.font = pygame.font.SysFont("segoeui", 15, bold=True)
        self.small_font = pygame.font.SysFont("segoeui", 13, bold=True)

        self.panels = [
            pygame.Rect(42, 16, 240, 88),                     # Lewy górny (piesi: główne + boczne)
            pygame.Rect(WIDTH - 258, 18, 240, 146),           # Prawy górny (górna jezdnia)
            pygame.Rect(42, 538, 252, 166),                   # Lewy dolny (sterowanie + dolna jezdnia)
            pygame.Rect(584, HEIGHT - 46, 475, 32),           # Pasek statusu + aktywna faza świateł
        ]

        self.btn_start = Button(
            pygame.Rect(54, 550, 108, 30),
            "Start",
            simulation.start,
            active_color=(110, 212, 134),
        )
        self.btn_stop = Button(
            pygame.Rect(174, 550, 108, 30),
            "Stop",
            simulation.stop,
            active_color=(228, 114, 114),
        )

        self.buttons: list[Button] = [
            # Lewy górny róg: piesi
            Button(
                pygame.Rect(54, 24, 216, 32),
                "Add man (Main crosswalk)",
                simulation.spawn_pedestrian,
            ),
            Button(
                pygame.Rect(54, 62, 216, 32),
                "Add man (Side crosswalk)",
                simulation.spawn_side_pedestrian,
            ),
            # Prawy górny róg: pojazdy na górną jezdnię (w lewo)
            Button(
                pygame.Rect(WIDTH - 246, 28, 216, 34),
                "Add a slow car (Semi)",
                lambda: simulation.spawn_vehicle("top", "slow"),
            ),
            Button(
                pygame.Rect(WIDTH - 246, 72, 216, 34),
                "Add a average car (SUV)",
                lambda: simulation.spawn_vehicle("top", "average"),
            ),
            Button(
                pygame.Rect(WIDTH - 246, 116, 216, 34),
                "Add a fast car (Sport)",
                lambda: simulation.spawn_vehicle("top", "fast"),
            ),
            # Lewy dolny róg: Start/Stop + dolna jezdnia
            self.btn_start,
            self.btn_stop,
            Button(
                pygame.Rect(54, 590, 228, 30),
                "Add a slow car (Semi)",
                lambda: simulation.spawn_vehicle("bottom", "slow"),
            ),
            Button(
                pygame.Rect(54, 628, 228, 30),
                "Add a average car (SUV)",
                lambda: simulation.spawn_vehicle("bottom", "average"),
            ),
            Button(
                pygame.Rect(54, 666, 228, 30),
                "Add a fast car (Sport)",
                lambda: simulation.spawn_vehicle("bottom", "fast"),
            ),
            # Prawy dolny róg: Exit
            Button(
                pygame.Rect(WIDTH - 134, HEIGHT - 50, 112, 36),
                "Exit",
                on_exit,
                base_color=(135, 52, 56),
                hover_color=(168, 66, 70),
            ),
        ]

    def handle_event(self, event: pygame.event.Event) -> None:
        for btn in self.buttons:
            btn.handle_event(event)

    def draw(self, surface: pygame.Surface) -> None:
        self.btn_start.is_active = self.simulation.is_running
        self.btn_stop.is_active = not self.simulation.is_running

        for panel in self.panels:
            card = pygame.Surface(panel.size, pygame.SRCALPHA)
            pygame.draw.rect(card, (22, 28, 36, 196), card.get_rect(), border_radius=8)
            pygame.draw.rect(card, (105, 120, 138, 120), card.get_rect(), 1, border_radius=8)
            surface.blit(card, panel.topleft)

        for btn in self.buttons:
            btn.draw(surface, self.font)

        state_str = "RUNNING" if self.simulation.is_running else "PAUSED"
        light_str = self.simulation.traffic_lights.status_label()
        info = (
            f"Status: {state_str}  |  Lights: {light_str}  |  "
            f"Cars: {len(self.simulation.vehicles)}  |  Ped: {len(self.simulation.pedestrians)}"
        )
        text_surf = self.small_font.render(info, True, (226, 234, 242))
        surface.blit(text_surf, (598, HEIGHT - 39))