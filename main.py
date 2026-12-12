import sys
import pygame
from src.config import WIDTH, HEIGHT, FPS, WINDOW_TITLE
from src.core.simulation import Simulation
from src.ui.hud import HUD


def main() -> None:
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(WINDOW_TITLE)
    clock = pygame.time.Clock()

    running = True

    def stop_app() -> None:
        nonlocal running
        running = False

    simulation = Simulation()
    hud = HUD(simulation, on_exit=stop_app)

    while running:
        # Ograniczenie dt do 50 ms zapobiega przeskokom przy przeciąganiu okna
        dt = min(clock.tick(FPS) / 1000.0, 0.05)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            else:
                hud.handle_event(event)

        simulation.update(dt)
        simulation.draw(screen)
        hud.draw(screen)
        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()