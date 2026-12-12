from collections.abc import Callable
import pygame
from src.config import WIDTH, HEIGHT, COLOR_BTN_ACTIVE_START, COLOR_BTN_ACTIVE_STOP
from src.ui.button import Button
from src.core.simulation import Simulation


class HUD:
    def __init__(self, simulation: Simulation, on_exit: Callable[[], None]) -> None:
        self.simulation = simulation
        self.font = pygame.font.SysFont("segoeui", 16, bold=True)
        self.small_font = pygame.font.SysFont("segoeui", 14)

        self.btn_start = Button(
            pygame.Rect(110, 514, 150, 32),
            "Start",
            simulation.start,
            active_color=COLOR_BTN_ACTIVE_START,
        )
        self.btn_stop = Button(
            pygame.Rect(110, 554, 150, 32),
            "Stop",
            simulation.stop,
            active_color=COLOR_BTN_ACTIVE_STOP,
        )

        self.buttons: list[Button] = [
            # Lewy górny róg: pieszy
            Button(
                pygame.Rect(55, 36, 210, 36),
                "Add a slow man",
                simulation.spawn_pedestrian,
            ),
            # Prawy górny róg: pojazdy na górną jezdnię (w lewo)
            Button(
                pygame.Rect(WIDTH - 245, 30, 215, 34),
                "Add a slow car (Semi)",
                lambda: simulation.spawn_vehicle("top", "slow"),
            ),
            Button(
                pygame.Rect(WIDTH - 245, 74, 215, 34),
                "Add a average car (SUV)",
                lambda: simulation.spawn_vehicle("top", "average"),
            ),
            Button(
                pygame.Rect(WIDTH - 245, 118, 215, 34),
                "Add a fast car (Sport)",
                lambda: simulation.spawn_vehicle("top", "fast"),
            ),
            # Lewy dolny róg: Start/Stop + pojazdy na dolną jezdnię (w prawo)
            self.btn_start,
            self.btn_stop,
            Button(
                pygame.Rect(80, 594, 215, 32),
                "Add a slow car (Semi)",
                lambda: simulation.spawn_vehicle("bottom", "slow"),
            ),
            Button(
                pygame.Rect(80, 634, 215, 32),
                "Add a average car (SUV)",
                lambda: simulation.spawn_vehicle("bottom", "average"),
            ),
            Button(
                pygame.Rect(80, 674, 215, 32),
                "Add a fast car (Sport)",
                lambda: simulation.spawn_vehicle("bottom", "fast"),
            ),
            # Prawy dolny róg: Exit
            Button(
                pygame.Rect(WIDTH - 145, HEIGHT - 54, 115, 36),
                "Exit",
                on_exit,
            ),
        ]

    def handle_event(self, event: pygame.event.Event) -> None:
        for btn in self.buttons:
            btn.handle_event(event)

    def draw(self, surface: pygame.Surface) -> None:
        self.btn_start.is_active = self.simulation.is_running
        self.btn_stop.is_active = not self.simulation.is_running

        for btn in self.buttons:
            btn.draw(surface, self.font)

        # Podgląd stanu i liczby obiektów w prawym dolnym narożniku
        state_str = "RUNNING" if self.simulation.is_running else "PAUSED"
        info = f"Status: {state_str}  |  Cars: {len(self.simulation.vehicles)}  |  Pedestrians: {len(self.simulation.pedestrians)}"
        text_surf = self.small_font.render(info, True, (235, 245, 235))
        surface.blit(text_surf, (585, HEIGHT - 34))