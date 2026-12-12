from collections.abc import Callable
import pygame
from src.config import COLOR_BTN_BG, COLOR_BTN_HOVER, COLOR_BTN_BORDER, COLOR_BTN_TEXT


class Button:
    def __init__(
        self,
        rect: pygame.Rect,
        text: str,
        callback: Callable[[], None],
        active_color: tuple[int, int, int] | None = None,
    ) -> None:
        self.rect = rect
        self.text = text
        self.callback = callback
        self.active_color = active_color
        self.is_active = False
        self.is_hovered = False

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.is_hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.callback()
                return True
        return False

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        if self.is_active and self.active_color is not None:
            bg = self.active_color
        elif self.is_hovered:
            bg = COLOR_BTN_HOVER
        else:
            bg = COLOR_BTN_BG

        pygame.draw.rect(surface, bg, self.rect, border_radius=4)
        pygame.draw.rect(surface, COLOR_BTN_BORDER, self.rect, width=2, border_radius=4)

        label = font.render(self.text, True, COLOR_BTN_TEXT)
        label_rect = label.get_rect(center=self.rect.center)
        surface.blit(label, label_rect)