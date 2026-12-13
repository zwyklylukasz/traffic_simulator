from collections.abc import Callable
import pygame


class Button:
    def __init__(
        self,
        rect: pygame.Rect,
        text: str,
        callback: Callable[[], None],
        active_color: tuple[int, int, int] | None = None,
        base_color: tuple[int, int, int] = (52, 62, 74),
        hover_color: tuple[int, int, int] = (72, 86, 102),
    ) -> None:
        self.rect = rect
        self.text = text
        self.callback = callback
        self.active_color = active_color
        self.base_color = base_color
        self.hover_color = hover_color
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
            text_color = (18, 24, 22)
        elif self.is_hovered:
            bg = self.hover_color
            text_color = (245, 248, 252)
        else:
            bg = self.base_color
            text_color = (232, 238, 244)

        pygame.draw.rect(surface, bg, self.rect, border_radius=6)
        border = (130, 148, 168) if self.is_hovered else (92, 106, 122)
        pygame.draw.rect(surface, border, self.rect, width=1, border_radius=6)

        label = font.render(self.text, True, text_color)
        label_rect = label.get_rect(center=self.rect.center)
        surface.blit(label, label_rect)