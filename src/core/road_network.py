import math
import pygame
from src.config import (
    WIDTH,
    HEIGHT,
    COLOR_GRASS,
    COLOR_ROAD,
    COLOR_LINE,
    COLOR_CROSSWALK,
    H_ROAD_TOP,
    H_ROAD_MID,
    H_ROAD_BOTTOM,
    V_ROAD_LEFT,
    V_ROAD_MID,
    V_ROAD_RIGHT,
    LANE_WIDTH,
    HORIZONTAL_LANES,
    VERTICAL_LANES,
    CROSSWALK_X_START,
    CROSSWALK_X_END,
)


def sample_quadratic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    steps: int = 36,
) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        inv = 1.0 - t
        x = inv * inv * p0[0] + 2.0 * inv * t * p1[0] + t * t * p2[0]
        y = inv * inv * p0[1] + 2.0 * inv * t * p1[1] + t * t * p2[1]
        points.append((x, y))
    return points


# Trajektorie środków pojazdów (dokładnie od krawędzi wlotu do krawędzi wylotu skrzyżowania)
TURN_CONTROL_POINTS: dict[tuple[int, str], tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = {
    # Górna jezdnia (zachód) -> skręt w prawo (na północ) z pasa 0
    (0, "right"): ((float(V_ROAD_RIGHT), HORIZONTAL_LANES[0]), (VERTICAL_LANES["north"], HORIZONTAL_LANES[0]), (VERTICAL_LANES["north"], float(H_ROAD_TOP))),
    # Górna jezdnia (zachód) -> skręt w lewo (na południe) z pasa 1
    (1, "left"): ((float(V_ROAD_RIGHT), HORIZONTAL_LANES[1]), (VERTICAL_LANES["south"], HORIZONTAL_LANES[1]), (VERTICAL_LANES["south"], float(H_ROAD_BOTTOM))),
    # Dolna jezdnia (wschód) -> skręt w lewo (na północ) z pasa 2
    (2, "left"): ((float(V_ROAD_LEFT), HORIZONTAL_LANES[2]), (VERTICAL_LANES["north"], HORIZONTAL_LANES[2]), (VERTICAL_LANES["north"], float(H_ROAD_TOP))),
    # Dolna jezdnia (wschód) -> skręt w prawo (na południe) z pasa 3
    (3, "right"): ((float(V_ROAD_LEFT), HORIZONTAL_LANES[3]), (VERTICAL_LANES["south"], HORIZONTAL_LANES[3]), (VERTICAL_LANES["south"], float(H_ROAD_BOTTOM))),
}

TURN_PATHS: dict[tuple[int, str], list[tuple[float, float]]] = {
    key: sample_quadratic_bezier(*pts) for key, pts in TURN_CONTROL_POINTS.items()
}

# Oznakowanie poziome na asfalcie (krawędzie pasów łączące się płynnie z liniami dróg)
GUIDE_CONTROL_POINTS: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = [
    # Wewnętrzna krawędź skrętu w prawo z góry (łączy przerywaną y=290 z osią pionową x=490)
    ((float(V_ROAD_RIGHT), float(H_ROAD_TOP + LANE_WIDTH)), (float(V_ROAD_MID), float(H_ROAD_TOP + LANE_WIDTH)), (float(V_ROAD_MID), float(H_ROAD_TOP))),
    # Wewnętrzna krawędź skrętu w lewo z góry (łączy ciągłą y=360 z osią pionową x=490)
    ((float(V_ROAD_RIGHT), float(H_ROAD_MID)), (float(V_ROAD_MID), float(H_ROAD_MID)), (float(V_ROAD_MID), float(H_ROAD_BOTTOM))),
    # Wewnętrzna krawędź skrętu w lewo z dołu (łączy ciągłą y=360 z osią pionową x=490)
    ((float(V_ROAD_LEFT), float(H_ROAD_MID)), (float(V_ROAD_MID), float(H_ROAD_MID)), (float(V_ROAD_MID), float(H_ROAD_TOP))),
    # Wewnętrzna krawędź skrętu w prawo z dołu (łączy przerywaną y=430 z osią pionową x=490)
    ((float(V_ROAD_LEFT), float(H_ROAD_MID + LANE_WIDTH)), (float(V_ROAD_MID), float(H_ROAD_MID + LANE_WIDTH)), (float(V_ROAD_MID), float(H_ROAD_BOTTOM))),
]

TURN_EXIT_DIR: dict[tuple[int, str], str] = {
    (0, "right"): "north",
    (1, "left"): "south",
    (2, "left"): "north",
    (3, "right"): "south",
}


class RoadNetwork:
    def __init__(self) -> None:
        self.guide_curves = [sample_quadratic_bezier(*pts, steps=28) for pts in GUIDE_CONTROL_POINTS]

    def draw(self, surface: pygame.Surface) -> None:
        # 1. Tło — 4 zielone narożniki
        surface.fill(COLOR_GRASS)

        # 2. Asfalt — jezdnia pozioma i pionowa
        pygame.draw.rect(surface, COLOR_ROAD, (0, H_ROAD_TOP, WIDTH, H_ROAD_BOTTOM - H_ROAD_TOP))
        pygame.draw.rect(surface, COLOR_ROAD, (V_ROAD_LEFT, 0, V_ROAD_RIGHT - V_ROAD_LEFT, HEIGHT))

        # 3. Białe krawędzie dróg
        self._draw_road_borders(surface)

        # 4. Ciągła linia rozdzielająca kierunki na głównej jezdni (przerywana tylko na środku skrzyżowania)
        pygame.draw.line(surface, COLOR_LINE, (0, H_ROAD_MID), (V_ROAD_LEFT, H_ROAD_MID), 4)
        pygame.draw.line(surface, COLOR_LINE, (V_ROAD_RIGHT, H_ROAD_MID), (WIDTH, H_ROAD_MID), 4)

        # 5. Przerywane linie między pasami tego samego kierunku (poziome)
        upper_dash_y = H_ROAD_TOP + LANE_WIDTH
        lower_dash_y = H_ROAD_MID + LANE_WIDTH
        self._draw_dashed_line(surface, (0, upper_dash_y), (V_ROAD_LEFT, upper_dash_y), 24, 18, 3)
        self._draw_dashed_line(surface, (V_ROAD_RIGHT, upper_dash_y), (WIDTH, upper_dash_y), 24, 18, 3)
        self._draw_dashed_line(surface, (0, lower_dash_y), (V_ROAD_LEFT, lower_dash_y), 24, 18, 3)
        self._draw_dashed_line(surface, (V_ROAD_RIGHT, lower_dash_y), (WIDTH, lower_dash_y), 24, 18, 3)

        # 6. Przerywana linia na drodze pionowej
        self._draw_dashed_line(surface, (V_ROAD_MID, 0), (V_ROAD_MID, H_ROAD_TOP), 20, 16, 3)
        self._draw_dashed_line(surface, (V_ROAD_MID, H_ROAD_BOTTOM), (V_ROAD_MID, HEIGHT), 20, 16, 3)

        # 7. Przerywane łuki prowadzące skręty na skrzyżowaniu
        for curve in self.guide_curves:
            self._draw_dashed_polyline(surface, curve, dash_len=14, gap_len=12, width=2, color=(COLOR_LINE))

        # 8. Przejście dla pieszych (zebra)
        stripe_h = 16
        stripe_gap = 14
        y = H_ROAD_TOP + 10
        while y + stripe_h <= H_ROAD_BOTTOM - 8:
            pygame.draw.rect(
                surface,
                COLOR_CROSSWALK,
                (CROSSWALK_X_START, y, CROSSWALK_X_END - CROSSWALK_X_START, stripe_h),
            )
            y += stripe_h + stripe_gap

    def _draw_road_borders(self, surface: pygame.Surface) -> None:
        # Poziome krawędzie z przerwą na skrzyżowanie
        pygame.draw.line(surface, COLOR_LINE, (0, H_ROAD_TOP), (V_ROAD_LEFT, H_ROAD_TOP), 3)
        pygame.draw.line(surface, COLOR_LINE, (V_ROAD_RIGHT, H_ROAD_TOP), (WIDTH, H_ROAD_TOP), 3)
        pygame.draw.line(surface, COLOR_LINE, (0, H_ROAD_BOTTOM), (V_ROAD_LEFT, H_ROAD_BOTTOM), 3)
        pygame.draw.line(surface, COLOR_LINE, (V_ROAD_RIGHT, H_ROAD_BOTTOM), (WIDTH, H_ROAD_BOTTOM), 3)

        # Pionowe krawędzie z przerwą na jezdnię poziomą
        pygame.draw.line(surface, COLOR_LINE, (V_ROAD_LEFT, 0), (V_ROAD_LEFT, H_ROAD_TOP), 3)
        pygame.draw.line(surface, COLOR_LINE, (V_ROAD_RIGHT, 0), (V_ROAD_RIGHT, H_ROAD_TOP), 3)
        pygame.draw.line(surface, COLOR_LINE, (V_ROAD_LEFT, H_ROAD_BOTTOM), (V_ROAD_LEFT, HEIGHT), 3)
        pygame.draw.line(surface, COLOR_LINE, (V_ROAD_RIGHT, H_ROAD_BOTTOM), (V_ROAD_RIGHT, HEIGHT), 3)

    @staticmethod
    def _draw_dashed_line(
        surface: pygame.Surface,
        start: tuple[float, float],
        end: tuple[float, float],
        dash_len: float,
        gap_len: float,
        width: int,
    ) -> None:
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        dist = math.hypot(dx, dy)
        if dist == 0:
            return
        ux, uy = dx / dist, dy / dist
        pos = 0.0
        while pos < dist:
            seg_end = min(pos + dash_len, dist)
            p1 = (start[0] + ux * pos, start[1] + uy * pos)
            p2 = (start[0] + ux * seg_end, start[1] + uy * seg_end)
            pygame.draw.line(surface, COLOR_LINE, p1, p2, width)
            pos += dash_len + gap_len

    @staticmethod
    def _draw_dashed_polyline(
        surface: pygame.Surface,
        points: list[tuple[float, float]],
        dash_len: float,
        gap_len: float,
        width: int,
        color: tuple[int, int, int],
    ) -> None:
        draw_mode = True
        remaining = dash_len
        for i in range(len(points) - 1):
            x1, y1 = points[i]
            x2, y2 = points[i + 1]
            seg_len = math.hypot(x2 - x1, y2 - y1)
            if seg_len == 0:
                continue
            ux, uy = (x2 - x1) / seg_len, (y2 - y1) / seg_len
            traveled = 0.0
            while traveled < seg_len:
                step = min(remaining, seg_len - traveled)
                nx, ny = x1 + ux * (traveled + step), y1 + uy * (traveled + step)
                if draw_mode:
                    pygame.draw.line(surface, color, (x1 + ux * traveled, y1 + uy * traveled), (nx, ny), width)
                traveled += step
                remaining -= step
                if remaining <= 1e-4:
                    draw_mode = not draw_mode
                    remaining = dash_len if draw_mode else gap_len