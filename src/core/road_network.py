import math
import random
import pygame
from src.config import (
    WIDTH,
    HEIGHT,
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
    CROSSWALK_STOP_WEST,
    CROSSWALK_STOP_EAST,
    INTERSECTION_STOP_WEST,
    INTERSECTION_STOP_EAST,
    INTERSECTION_STOP_NORTH,
    INTERSECTION_STOP_SOUTH,
    NORTH_CROSSWALK_Y_START,
    NORTH_CROSSWALK_Y_END,
    SOUTH_CROSSWALK_Y_START,
    SOUTH_CROSSWALK_Y_END,
)


def sample_cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 44,
) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = (u ** 3) * p0[0] + 3 * (u ** 2) * t * p1[0] + 3 * u * (t ** 2) * p2[0] + (t ** 3) * p3[0]
        y = (u ** 3) * p0[1] + 3 * (u ** 2) * t * p1[1] + 3 * u * (t ** 2) * p2[1] + (t ** 3) * p3[1]
        points.append((x, y))
    return points


def sample_arc(
    cx: float,
    cy: float,
    radius: float,
    start_deg: float,
    end_deg: float,
    steps: int = 32,
) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for i in range(steps + 1):
        ang = math.radians(start_deg + (end_deg - start_deg) * (i / steps))
        points.append((cx + math.cos(ang) * radius, cy + math.sin(ang) * radius))
    return points


def resample_by_arc_length(points: list[tuple[float, float]], step: float = 2.0) -> list[tuple[float, float]]:
    """Próbkuje krzywą w równych odstępach długości łuku (eliminuje nierówne kreski)."""
    if len(points) < 2:
        return points
    cum = [0.0]
    for i in range(1, len(points)):
        cum.append(cum[-1] + math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]))
    total = cum[-1]
    if total <= 1e-4:
        return points

    out: list[tuple[float, float]] = []
    dist = 0.0
    seg = 0
    while dist <= total:
        while seg < len(cum) - 2 and cum[seg + 1] < dist:
            seg += 1
        seg_len = cum[seg + 1] - cum[seg]
        frac = 0.0 if seg_len <= 1e-6 else (dist - cum[seg]) / seg_len
        x = points[seg][0] + (points[seg + 1][0] - points[seg][0]) * frac
        y = points[seg][1] + (points[seg + 1][1] - points[seg][1]) * frac
        out.append((x, y))
        dist += step
    if out[-1] != points[-1]:
        out.append(points[-1])
    return out


# Trajektorie środków pojazdów:
# - prawoskręty: dokładne ćwiartki okręgu (r = 35 px)
# - lewoskręty: ściśle wypukłe krzywe sześcienne Béziera (bezkolizyjne mijanie prawymi bokami, prześwit > 53 px)
TURN_PATHS: dict[tuple[int | str, str], list[tuple[float, float]]] = {
    (0, "right"): sample_arc(float(V_ROAD_RIGHT), float(H_ROAD_TOP), LANE_WIDTH * 0.5, 90.0, 180.0, steps=28),
    (1, "left"): sample_cubic_bezier(
        (float(V_ROAD_RIGHT), HORIZONTAL_LANES[1]),
        (float(V_ROAD_RIGHT) - 25.0, HORIZONTAL_LANES[1]),
        (VERTICAL_LANES["south"], float(H_ROAD_BOTTOM) - 40.0),
        (VERTICAL_LANES["south"], float(H_ROAD_BOTTOM)),
        steps=44,
    ),
    (2, "left"): sample_cubic_bezier(
        (float(V_ROAD_LEFT), HORIZONTAL_LANES[2]),
        (float(V_ROAD_LEFT) + 25.0, HORIZONTAL_LANES[2]),
        (VERTICAL_LANES["north"], float(H_ROAD_TOP) + 40.0),
        (VERTICAL_LANES["north"], float(H_ROAD_TOP)),
        steps=44,
    ),
    (3, "right"): sample_arc(float(V_ROAD_LEFT), float(H_ROAD_BOTTOM), LANE_WIDTH * 0.5, -90.0, 0.0, steps=28),
    # Wlot z północy (x=455, jazda w dół)
    ("north", "right"): sample_arc(float(V_ROAD_LEFT), float(H_ROAD_TOP), LANE_WIDTH * 0.5, 0.0, 90.0, steps=28),
    ("north", "left"): sample_cubic_bezier(
        (VERTICAL_LANES["south"], float(H_ROAD_TOP)),
        (VERTICAL_LANES["south"], float(H_ROAD_TOP) + 45.0),
        (float(V_ROAD_RIGHT) - 45.0, HORIZONTAL_LANES[2]),
        (float(V_ROAD_RIGHT), HORIZONTAL_LANES[2]),
        steps=44,
    ),
    # Wlot z południa (x=525, jazda w górę)
    ("south", "right"): sample_arc(float(V_ROAD_RIGHT), float(H_ROAD_BOTTOM), LANE_WIDTH * 0.5, 180.0, 270.0, steps=28),
    ("south", "left"): sample_cubic_bezier(
        (VERTICAL_LANES["north"], float(H_ROAD_BOTTOM)),
        (VERTICAL_LANES["north"], float(H_ROAD_BOTTOM) - 45.0),
        (float(V_ROAD_LEFT) + 45.0, HORIZONTAL_LANES[1]),
        (float(V_ROAD_LEFT), HORIZONTAL_LANES[1]),
        steps=44,
    ),
}

# Cztery niezależne linie prowadzące (po jednej w każdej ćwiartce skrzyżowania — żadne się nie przecinają)
GUIDE_CURVES: list[list[tuple[float, float]]] = [
    # NE: rozdział pasa 0 i 1 przy skręcie w prawo na północ
    sample_arc(float(V_ROAD_RIGHT), float(H_ROAD_TOP), float(LANE_WIDTH), 90.0, 180.0, steps=40),
    # SW: rozdział pasa 2 i 3 przy skręcie w prawo na południe
    sample_arc(float(V_ROAD_LEFT), float(H_ROAD_BOTTOM), float(LANE_WIDTH), -90.0, 0.0, steps=40),
    # SE: wewnętrzna krawędź lewoskrętu z górnej jezdni na południe
    sample_cubic_bezier(
        (float(V_ROAD_RIGHT), float(H_ROAD_MID)),
        (float(V_ROAD_RIGHT) - 15.0, float(H_ROAD_MID)),
        (float(V_ROAD_MID), float(H_ROAD_BOTTOM) - 30.0),
        (float(V_ROAD_MID), float(H_ROAD_BOTTOM)),
        steps=48,
    ),
    # NW: wewnętrzna krawędź lewoskrętu z dolnej jezdni na północ
    sample_cubic_bezier(
        (float(V_ROAD_LEFT), float(H_ROAD_MID)),
        (float(V_ROAD_LEFT) + 15.0, float(H_ROAD_MID)),
        (float(V_ROAD_MID), float(H_ROAD_TOP) + 30.0),
        (float(V_ROAD_MID), float(H_ROAD_TOP)),
        steps=48,
    ),
]

TURN_EXIT_DIR: dict[tuple[int, str], str] = {
    (0, "right"): "north",
    (1, "left"): "south",
    (2, "left"): "north",
    (3, "right"): "south",
}

SIDE_TURN_EXIT_LANE: dict[tuple[str, str], int] = {
    ("north", "right"): 0,  # górna jezdnia (zachód)
    ("north", "left"): 2,   # dolna jezdnia (wschód)
    ("south", "right"): 3,  # dolna jezdnia (wschód)
    ("south", "left"): 1,   # górna jezdnia (zachód)
}

# Paleta środowiskowa
GRASS_BASE = (74, 122, 60)
ASPHALT_BASE = (46, 50, 56)
SIDEWALK_BASE = (182, 184, 179)
SIDEWALK_LINE = (156, 158, 152)
CURB_LIGHT = (208, 210, 204)
CURB_DARK = (34, 37, 42)
PAINT_WHITE = (232, 232, 224)
SIDEWALK_W = 24
CORNER_RADIUS = 14


class RoadNetwork:
    def __init__(self) -> None:
        self.guide_curves = [resample_by_arc_length(c, step=1.5) for c in GUIDE_CURVES]
        self.background = self._build_static_scene()

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.background, (0, 0))

    # ------------------------------------------------------------------
    # Budowanie statycznego tła (wywoływane raz przy starcie)
    # ------------------------------------------------------------------
    def _build_static_scene(self) -> pygame.Surface:
        rng = random.Random(42)
        bg = pygame.Surface((WIDTH, HEIGHT)).convert()

        self._draw_textured_grass(bg, rng)
        self._draw_sidewalks(bg)
        self._draw_textured_asphalt(bg, rng)
        self._draw_road_markings(bg)

        shadow_layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        decor_layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._build_environment(bg, shadow_layer, decor_layer, rng)

        bg.blit(shadow_layer, (0, 0))
        bg.blit(decor_layer, (0, 0))
        return bg

    def _draw_textured_grass(self, surface: pygame.Surface, rng: random.Random) -> None:
        tile_size = 128
        tile = pygame.Surface((tile_size, tile_size))
        tile.fill(GRASS_BASE)

        for _ in range(900):
            x = rng.randint(0, tile_size - 1)
            y = rng.randint(0, tile_size - 1)
            col = rng.choice([(66, 112, 53), (82, 132, 66), (62, 106, 50), (88, 138, 70)])
            tile.fill(col, (x, y, rng.randint(1, 3), rng.randint(1, 2)))

        for x in range(0, WIDTH, tile_size):
            for y in range(0, HEIGHT, tile_size):
                surface.blit(tile, (x, y))

        patches = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for _ in range(28):
            px = rng.randint(-40, WIDTH + 40)
            py = rng.randint(-40, HEIGHT + 40)
            rw = rng.randint(70, 210)
            rh = rng.randint(50, 150)
            col = rng.choice([(52, 92, 42, 32), (96, 148, 72, 26), (110, 140, 68, 20)])
            pygame.draw.ellipse(patches, col, (px - rw // 2, py - rh // 2, rw, rh))
        surface.blit(patches, (0, 0))

    def _draw_sidewalks(self, surface: pygame.Surface) -> None:
        sw = SIDEWALK_W
        rects = [
            pygame.Rect(0, H_ROAD_TOP - sw, WIDTH, sw),
            pygame.Rect(0, H_ROAD_BOTTOM, WIDTH, sw),
            pygame.Rect(V_ROAD_LEFT - sw, 0, sw, HEIGHT),
            pygame.Rect(V_ROAD_RIGHT, 0, sw, HEIGHT),
        ]
        for r in rects:
            pygame.draw.rect(surface, SIDEWALK_BASE, r)

        for x in range(0, WIDTH, 28):
            if not (V_ROAD_LEFT - sw < x < V_ROAD_RIGHT + sw):
                pygame.draw.line(surface, SIDEWALK_LINE, (x, H_ROAD_TOP - sw), (x, H_ROAD_TOP), 1)
                pygame.draw.line(surface, SIDEWALK_LINE, (x, H_ROAD_BOTTOM), (x, H_ROAD_BOTTOM + sw), 1)
        for y in range(0, HEIGHT, 28):
            if not (H_ROAD_TOP - sw < y < H_ROAD_BOTTOM + sw):
                pygame.draw.line(surface, SIDEWALK_LINE, (V_ROAD_LEFT - sw, y), (V_ROAD_LEFT, y), 1)
                pygame.draw.line(surface, SIDEWALK_LINE, (V_ROAD_RIGHT, y), (V_ROAD_RIGHT + sw, y), 1)

        border_col = (118, 122, 114)
        pygame.draw.line(surface, border_col, (0, H_ROAD_TOP - sw), (V_ROAD_LEFT - sw, H_ROAD_TOP - sw), 2)
        pygame.draw.line(surface, border_col, (V_ROAD_RIGHT + sw, H_ROAD_TOP - sw), (WIDTH, H_ROAD_TOP - sw), 2)
        pygame.draw.line(surface, border_col, (0, H_ROAD_BOTTOM + sw), (V_ROAD_LEFT - sw, H_ROAD_BOTTOM + sw), 2)
        pygame.draw.line(surface, border_col, (V_ROAD_RIGHT + sw, H_ROAD_BOTTOM + sw), (WIDTH, H_ROAD_BOTTOM + sw), 2)
        pygame.draw.line(surface, border_col, (V_ROAD_LEFT - sw, 0), (V_ROAD_LEFT - sw, H_ROAD_TOP - sw), 2)
        pygame.draw.line(surface, border_col, (V_ROAD_RIGHT + sw, 0), (V_ROAD_RIGHT + sw, H_ROAD_TOP - sw), 2)
        pygame.draw.line(surface, border_col, (V_ROAD_LEFT - sw, H_ROAD_BOTTOM + sw), (V_ROAD_LEFT - sw, HEIGHT), 2)
        pygame.draw.line(surface, border_col, (V_ROAD_RIGHT + sw, H_ROAD_BOTTOM + sw), (V_ROAD_RIGHT + sw, HEIGHT), 2)

        tactile_col = (212, 192, 96)
        pygame.draw.rect(surface, tactile_col, (CROSSWALK_X_START, H_ROAD_TOP - 8, CROSSWALK_X_END - CROSSWALK_X_START, 6))
        pygame.draw.rect(surface, tactile_col, (CROSSWALK_X_START, H_ROAD_BOTTOM + 2, CROSSWALK_X_END - CROSSWALK_X_START, 6))

        # Płyty fakturowe przy nowych przejściach na bocznych ulicach
        for y_start, y_end in (
                (NORTH_CROSSWALK_Y_START, NORTH_CROSSWALK_Y_END),
                (SOUTH_CROSSWALK_Y_START, SOUTH_CROSSWALK_Y_END),
        ):
            pygame.draw.rect(surface, tactile_col, (V_ROAD_LEFT - 8, y_start, 6, y_end - y_start))
            pygame.draw.rect(surface, tactile_col, (V_ROAD_RIGHT + 2, y_start, 6, y_end - y_start))

    def _draw_textured_asphalt(self, surface: pygame.Surface, rng: random.Random) -> None:
        tile_size = 128
        tile = pygame.Surface((tile_size, tile_size))
        tile.fill(ASPHALT_BASE)
        for _ in range(1100):
            x = rng.randint(0, tile_size - 1)
            y = rng.randint(0, tile_size - 1)
            v = rng.randint(36, 62)
            tile.fill((v, v + 2, v + 5), (x, y, rng.randint(1, 2), rng.randint(1, 2)))

        h_rect = pygame.Rect(0, H_ROAD_TOP, WIDTH, H_ROAD_BOTTOM - H_ROAD_TOP)
        v_rect = pygame.Rect(V_ROAD_LEFT, 0, V_ROAD_RIGHT - V_ROAD_LEFT, HEIGHT)

        for clip_rect in (h_rect, v_rect):
            surface.set_clip(clip_rect)
            for x in range(clip_rect.left, clip_rect.right, tile_size):
                for y in range(clip_rect.top, clip_rect.bottom, tile_size):
                    surface.blit(tile, (x, y))
        surface.set_clip(None)

        wear = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for lane_y in HORIZONTAL_LANES.values():
            pygame.draw.rect(wear, (25, 27, 32, 42), (0, lane_y - 14, WIDTH, 9))
            pygame.draw.rect(wear, (25, 27, 32, 42), (0, lane_y + 5, WIDTH, 9))
        for lane_x in VERTICAL_LANES.values():
            pygame.draw.rect(wear, (25, 27, 32, 36), (lane_x - 14, 0, 9, HEIGHT))
            pygame.draw.rect(wear, (25, 27, 32, 36), (lane_x + 5, 0, 9, HEIGHT))
        surface.blit(wear, (0, 0))

        self._draw_curbs_with_rounded_corners(surface)

    def _draw_curbs_with_rounded_corners(self, surface: pygame.Surface) -> None:
        r = CORNER_RADIUS
        # Proste krawężniki skrócone o promień zaokrąglenia przy skrzyżowaniu
        segments = [
            ((0, H_ROAD_TOP), (V_ROAD_LEFT - r, H_ROAD_TOP)),
            ((V_ROAD_RIGHT + r, H_ROAD_TOP), (WIDTH, H_ROAD_TOP)),
            ((0, H_ROAD_BOTTOM), (V_ROAD_LEFT - r, H_ROAD_BOTTOM)),
            ((V_ROAD_RIGHT + r, H_ROAD_BOTTOM), (WIDTH, H_ROAD_BOTTOM)),
            ((V_ROAD_LEFT, 0), (V_ROAD_LEFT, H_ROAD_TOP - r)),
            ((V_ROAD_RIGHT, 0), (V_ROAD_RIGHT, H_ROAD_TOP - r)),
            ((V_ROAD_LEFT, H_ROAD_BOTTOM + r), (V_ROAD_LEFT, HEIGHT)),
            ((V_ROAD_RIGHT, H_ROAD_BOTTOM + r), (V_ROAD_RIGHT, HEIGHT)),
        ]
        for p1, p2 in segments:
            pygame.draw.line(surface, CURB_LIGHT, p1, p2, 4)
            pygame.draw.line(surface, CURB_DARK, p1, p2, 1)

        # Wygładzone (4x SSAA) zaokrąglone narożniki asfaltu i krawężników
        scale = 4
        pad = 6
        box_w = (V_ROAD_RIGHT - V_ROAD_LEFT) + 2 * (r + pad)
        box_h = (H_ROAD_BOTTOM - H_ROAD_TOP) + 2 * (r + pad)
        ox = V_ROAD_LEFT - r - pad
        oy = H_ROAD_TOP - r - pad

        hi = pygame.Surface((box_w * scale, box_h * scale), pygame.SRCALPHA)

        corners = [
            # (wierzchołek skrzyżowania, środek łuku, kąt startowy, kąt końcowy)
            ((V_ROAD_LEFT, H_ROAD_TOP), (V_ROAD_LEFT - r, H_ROAD_TOP - r), 0.0, 90.0),
            ((V_ROAD_RIGHT, H_ROAD_TOP), (V_ROAD_RIGHT + r, H_ROAD_TOP - r), 90.0, 180.0),
            ((V_ROAD_LEFT, H_ROAD_BOTTOM), (V_ROAD_LEFT - r, H_ROAD_BOTTOM + r), 270.0, 360.0),
            ((V_ROAD_RIGHT, H_ROAD_BOTTOM), (V_ROAD_RIGHT + r, H_ROAD_BOTTOM + r), 180.0, 270.0),
        ]

        for vertex, (cx, cy), a0, a1 in corners:
            arc_pts = sample_arc(float(cx), float(cy), float(r), a0, a1, steps=20)
            scaled_arc = [((px - ox) * scale, (py - oy) * scale) for px, py in arc_pts]
            scaled_vertex = ((vertex[0] - ox) * scale, (vertex[1] - oy) * scale)

            # Klin asfaltowy wypełniający zaokrąglenie rogu
            pygame.draw.polygon(hi, (*ASPHALT_BASE, 255), [scaled_vertex, *scaled_arc])
            # Wygładzona wstęga krawężnika (jasny rant + ciemna krawędź)
            self._draw_ribbon_on_surface(hi, scaled_arc, width=4.0 * scale, color=CURB_LIGHT)
            self._draw_ribbon_on_surface(hi, scaled_arc, width=1.2 * scale, color=CURB_DARK)

        smooth = pygame.transform.smoothscale(hi, (box_w, box_h))
        surface.blit(smooth, (ox, oy))

    def _draw_road_markings(self, surface: pygame.Surface) -> None:
        # 1. Podwójna ciągła (P-4) — przerwana na skrzyżowaniu oraz na prawym przejściu
        right_line_start = CROSSWALK_X_END + 8
        for offset in (-3, 3):
            pygame.draw.line(surface, PAINT_WHITE, (0, H_ROAD_MID + offset), (V_ROAD_LEFT - 2, H_ROAD_MID + offset), 2)
            pygame.draw.line(surface, PAINT_WHITE, (right_line_start, H_ROAD_MID + offset),
                             (WIDTH, H_ROAD_MID + offset), 2)

        # 2. Linie przerywane między pasami poziomymi
        upper_dash_y = H_ROAD_TOP + LANE_WIDTH
        lower_dash_y = H_ROAD_MID + LANE_WIDTH
        self._draw_dashed_line(surface, (0, upper_dash_y), (V_ROAD_LEFT - 4, upper_dash_y), 24, 20, 3, PAINT_WHITE)
        self._draw_dashed_line(surface, (right_line_start + 4, upper_dash_y), (WIDTH, upper_dash_y), 24, 20, 3,
                               PAINT_WHITE)
        self._draw_dashed_line(surface, (0, lower_dash_y), (V_ROAD_LEFT - 4, lower_dash_y), 24, 20, 3, PAINT_WHITE)
        self._draw_dashed_line(surface, (right_line_start + 4, lower_dash_y), (WIDTH, lower_dash_y), 24, 20, 3,
                               PAINT_WHITE)

        # 3. Przerywana linia na drodze pionowej (z przerwą na boczne przejścia dla pieszych)
        self._draw_dashed_line(surface, (V_ROAD_MID, 0), (V_ROAD_MID, NORTH_CROSSWALK_Y_START - 8), 20, 18, 3,
                               PAINT_WHITE)
        self._draw_dashed_line(surface, (V_ROAD_MID, SOUTH_CROSSWALK_Y_END + 8), (V_ROAD_MID, HEIGHT), 20, 18, 3,
                               PAINT_WHITE)

        # 4. Wygładzone (4x SSAA) linie prowadzące na skrzyżowaniu (identyczna szerokość i kolor co proste pasy)
        self._draw_antialiased_dashed_curves(
            surface,
            self.guide_curves,
            dash_len=14.0,
            gap_len=12.0,
            width=3.0,
            color=PAINT_WHITE,
            trim_ends=8.0,
        )

        # 5. Strzałki kierunkowe na pasach przed skrzyżowaniem
        self._draw_lane_arrow(surface, 710, HORIZONTAL_LANES[0], direction=-1, branch="right")
        self._draw_lane_arrow(surface, 710, HORIZONTAL_LANES[1], direction=-1, branch="left")
        self._draw_lane_arrow(surface, 335, HORIZONTAL_LANES[2], direction=1, branch="left")
        self._draw_lane_arrow(surface, 335, HORIZONTAL_LANES[3], direction=1, branch="right")
        self._draw_vertical_lane_arrow(surface, int(VERTICAL_LANES["south"]), 82, dy=1)
        self._draw_vertical_lane_arrow(surface, int(VERTICAL_LANES["north"]), 638, dy=-1)

        # 6. Linie zatrzymania przed skrzyżowaniem i prawym przejściem
        pygame.draw.line(surface, PAINT_WHITE, (INTERSECTION_STOP_WEST, H_ROAD_TOP + 8),
                         (INTERSECTION_STOP_WEST, H_ROAD_MID - 8), 4)
        pygame.draw.line(surface, PAINT_WHITE, (INTERSECTION_STOP_EAST, H_ROAD_MID + 8),
                         (INTERSECTION_STOP_EAST, H_ROAD_BOTTOM - 8), 4)
        pygame.draw.line(surface, PAINT_WHITE, (V_ROAD_LEFT + 8, INTERSECTION_STOP_NORTH),
                         (V_ROAD_MID - 6, INTERSECTION_STOP_NORTH), 4)
        pygame.draw.line(surface, PAINT_WHITE, (V_ROAD_MID + 6, INTERSECTION_STOP_SOUTH),
                         (V_ROAD_RIGHT - 8, INTERSECTION_STOP_SOUTH), 4)

        # 7. Główne przejście dla pieszych (po prawej — bez sygnalizacji)
        stripe_h = 16
        stripe_gap = 14
        y = H_ROAD_TOP + 10
        while y + stripe_h <= H_ROAD_BOTTOM - 8:
            pygame.draw.rect(
                surface,
                PAINT_WHITE,
                (CROSSWALK_X_START, y, CROSSWALK_X_END - CROSSWALK_X_START, stripe_h),
                border_radius=2,
            )
            y += stripe_h + stripe_gap

        # 8. Przejścia dla pieszych na bocznych ulicach (objęte sygnalizacją)
        stripe_w = 14
        v_gap = 12
        for cw_top, cw_bottom in (
                (NORTH_CROSSWALK_Y_START, NORTH_CROSSWALK_Y_END),
                (SOUTH_CROSSWALK_Y_START, SOUTH_CROSSWALK_Y_END),
        ):
            x = V_ROAD_LEFT + 11
            while x + stripe_w <= V_ROAD_RIGHT - 8:
                pygame.draw.rect(
                    surface,
                    PAINT_WHITE,
                    (x, cw_top, stripe_w, cw_bottom - cw_top),
                    border_radius=2,
                )
                x += stripe_w + v_gap

    def _draw_antialiased_dashed_curves(
        self,
        surface: pygame.Surface,
        curves: list[list[tuple[float, float]]],
        dash_len: float,
        gap_len: float,
        width: float,
        color: tuple[int, int, int],
        trim_ends: float = 8.0,
    ) -> None:
        """Renderuje gładkie przerywane łuki w 4-krotnym supersamplingu (brak schodkowania)."""
        scale = 4
        pad = 12
        ox = V_ROAD_LEFT - pad
        oy = H_ROAD_TOP - pad
        box_w = (V_ROAD_RIGHT - V_ROAD_LEFT) + 2 * pad
        box_h = (H_ROAD_BOTTOM - H_ROAD_TOP) + 2 * pad

        hi = pygame.Surface((box_w * scale, box_h * scale), pygame.SRCALPHA)
        period = dash_len + gap_len

        for curve in curves:
            if len(curve) < 3:
                continue

            # Długości kumulatywne wzdłuż równomiernie spróbkowanej krzywej
            cum = [0.0]
            for i in range(1, len(curve)):
                cum.append(cum[-1] + math.hypot(curve[i][0] - curve[i - 1][0], curve[i][1] - curve[i - 1][1]))
            total_len = cum[-1]
            usable = total_len - 2.0 * trim_ends
            if usable <= dash_len:
                continue

            # Wyśrodkowanie wzoru kresek na długości łuku dla symetrii
            n_dashes = max(1, int((usable + gap_len) // period))
            pattern_len = n_dashes * dash_len + (n_dashes - 1) * gap_len
            start_s = trim_ends + (usable - pattern_len) * 0.5

            for d_idx in range(n_dashes):
                s0 = start_s + d_idx * period
                s1 = s0 + dash_len
                dash_pts = self._slice_polyline(curve, cum, s0, s1)
                if len(dash_pts) >= 2:
                    scaled_pts = [((px - ox) * scale, (py - oy) * scale) for px, py in dash_pts]
                    self._draw_ribbon_on_surface(hi, scaled_pts, width=width * scale, color=color)

        smooth = pygame.transform.smoothscale(hi, (box_w, box_h))
        surface.blit(smooth, (ox, oy))

    @staticmethod
    def _slice_polyline(
        points: list[tuple[float, float]],
        cum: list[float],
        s0: float,
        s1: float,
    ) -> list[tuple[float, float]]:
        def interp(s: float) -> tuple[float, float]:
            for i in range(len(cum) - 1):
                if cum[i] <= s <= cum[i + 1]:
                    span = cum[i + 1] - cum[i]
                    f = 0.0 if span <= 1e-6 else (s - cum[i]) / span
                    return (
                        points[i][0] + (points[i + 1][0] - points[i][0]) * f,
                        points[i][1] + (points[i + 1][1] - points[i][1]) * f,
                    )
            return points[-1]

        out = [interp(s0)]
        for i, d in enumerate(cum):
            if s0 < d < s1:
                out.append(points[i])
        out.append(interp(s1))
        return out

    @staticmethod
    def _draw_ribbon_on_surface(
        surface: pygame.Surface,
        points: list[tuple[float, float]],
        width: float,
        color: tuple[int, int, int],
    ) -> None:
        if len(points) < 2:
            return
        half_w = width * 0.5
        left_side: list[tuple[float, float]] = []
        right_side: list[tuple[float, float]] = []

        n = len(points)
        for i in range(n):
            if i == 0:
                tx, ty = points[1][0] - points[0][0], points[1][1] - points[0][1]
            elif i == n - 1:
                tx, ty = points[-1][0] - points[-2][0], points[-1][1] - points[-2][1]
            else:
                tx, ty = points[i + 1][0] - points[i - 1][0], points[i + 1][1] - points[i - 1][1]

            length = math.hypot(tx, ty)
            if length <= 1e-6:
                continue
            nx, ny = -ty / length, tx / length
            px, py = points[i]
            left_side.append((px + nx * half_w, py + ny * half_w))
            right_side.append((px - nx * half_w, py - ny * half_w))

        if len(left_side) >= 2:
            poly = left_side + list(reversed(right_side))
            pygame.draw.polygon(surface, (*color, 255), poly)

    @staticmethod
    def _draw_lane_arrow(surface: pygame.Surface, cx: int, cy: int, direction: int, branch: str) -> None:
        col = (185, 188, 182)
        x_tail = cx - direction * 22
        x_head = cx + direction * 22
        pygame.draw.line(surface, col, (x_tail, cy), (x_head, cy), 4)
        pygame.draw.polygon(
            surface,
            col,
            [
                (x_head + direction * 9, cy),
                (x_head - direction * 3, cy - 7),
                (x_head - direction * 3, cy + 7),
            ],
        )
        if direction == -1:
            by = -1 if branch == "right" else 1
        else:
            by = 1 if branch == "right" else -1

        bx = cx - direction * 2
        tip_y = cy + by * 16
        pygame.draw.line(surface, col, (bx, cy), (bx, tip_y), 3)
        pygame.draw.polygon(
            surface,
            col,
            [
                (bx, tip_y + by * 7),
                (bx - 5, tip_y - by * 2),
                (bx + 5, tip_y - by * 2),
            ],
        )

    @staticmethod
    def _draw_vertical_lane_arrow(surface: pygame.Surface, cx: int, cy: int, dy: int) -> None:
        """Strzałka kierunkowa (prosto + lewo + prawo) na pasie wlotowym bocznej ulicy."""
        col = (185, 188, 182)
        y_tail = cy - dy * 18
        y_head = cy + dy * 18
        pygame.draw.line(surface, col, (cx, y_tail), (cx, y_head), 4)
        pygame.draw.polygon(
            surface,
            col,
            [(cx, y_head + dy * 8), (cx - 6, y_head - dy * 3), (cx + 6, y_head - dy * 3)],
        )
        # Odgałęzienia w lewo i w prawo
        pygame.draw.line(surface, col, (cx - 14, cy), (cx + 14, cy), 3)
        pygame.draw.polygon(surface, col, [(cx - 20, cy), (cx - 12, cy - 5), (cx - 12, cy + 5)])
        pygame.draw.polygon(surface, col, [(cx + 20, cy), (cx + 12, cy - 5), (cx + 12, cy + 5)])

    # ------------------------------------------------------------------
    # Otoczenie: budynki, ogródek, drzewa, żywopłoty, ławki, latarnie
    # ------------------------------------------------------------------
    def _build_environment(
        self,
        bg: pygame.Surface,
        shadow_layer: pygame.Surface,
        decor_layer: pygame.Surface,
        rng: random.Random,
    ) -> None:
        # Ścieżki do budynków
        self._draw_walkway(bg, pygame.Rect(736, 152, 34, 46))
        self._draw_walkway(bg, pygame.Rect(722, 524, 28, 30))
        self._draw_walkway(bg, pygame.Rect(1010, 524, 28, 30))
        self._draw_walkway(bg, pygame.Rect(122, 166, 30, 32))

        # Budynki (odsunięte od nowego przejścia i sygnalizatorów na x=582..696)
        self._draw_flat_roof_building(shadow_layer, decor_layer, pygame.Rect(664, 24, 178, 130))
        self._draw_pitched_house(
            shadow_layer,
            decor_layer,
            pygame.Rect(658, 550, 158, 98),
            roof_palette=((168, 86, 62), (144, 70, 50), (124, 58, 42), (184, 98, 72)),
        )
        pygame.draw.rect(bg, (158, 134, 102), (968, 646, 86, 18), border_radius=2)
        self._draw_pitched_house(
            shadow_layer,
            decor_layer,
            pygame.Rect(938, 550, 168, 98),
            roof_palette=((88, 102, 120), (72, 84, 100), (58, 68, 82), (104, 118, 138)),
        )
        self._draw_cafe_patio(bg, shadow_layer, decor_layer, pygame.Rect(52, 104, 172, 66))

        hedges = [
            pygame.Rect(656, 162, 72, 12),
            pygame.Rect(776, 162, 66, 12),
            pygame.Rect(652, 536, 64, 11),
            pygame.Rect(756, 536, 60, 11),
            pygame.Rect(934, 536, 68, 11),
            pygame.Rect(1044, 536, 64, 11),
            pygame.Rect(46, 172, 70, 10),
            pygame.Rect(158, 172, 68, 10),
        ]
        for h in hedges:
            self._draw_hedge(shadow_layer, decor_layer, h, rng)

        self._draw_bench(shadow_layer, decor_layer, 862, 176, horizontal=False)
        self._draw_bench(shadow_layer, decor_layer, 876, 540, horizontal=True)

        trees = [
            # Lewy górny
            (318, 44, 24), (358, 92, 20), (275, 134, 25), (344, 152, 22),
            (22, 140, 18), (370, 26, 17),
            # Prawy górny (dookoła biurowca)
            (618, 52, 22), (620, 118, 20), (886, 48, 24), (944, 72, 25),
            (912, 136, 23), (972, 148, 20),
            # Lewy dolny (teraz odsłonięty po przeniesieniu przycisków do Menu)
            (86, 574, 24), (162, 566, 22), (254, 572, 25), (342, 560, 23),
            (118, 650, 26), (218, 646, 23), (350, 634, 25), (326, 686, 20),
            (34, 638, 19),
            # Prawy dolny
            (614, 594, 22), (868, 606, 24), (906, 574, 18), (1152, 558, 25),
            (1222, 566, 23), (1196, 616, 20), (1254, 622, 18),
        ]
        for tx, ty, tr in trees:
            self._draw_tree(shadow_layer, decor_layer, tx, ty, tr, rng)

        bushes = [
            (296, 94, 10), (316, 166, 9), (866, 102, 10), (960, 110, 10),
            (846, 564, 10), (912, 622, 9), (1126, 610, 11),
            (142, 612, 10), (296, 618, 10), (622, 156, 9),
        ]
        for bx, by, br in bushes:
            self._draw_tree(shadow_layer, decor_layer, bx, by, br, rng, is_bush=True)

        for lx in (130, 320, 770, 980, 1170):
            self._draw_street_lamp(shadow_layer, decor_layer, lx, H_ROAD_TOP - 10, arm_dy=14)
            self._draw_street_lamp(shadow_layer, decor_layer, lx, H_ROAD_BOTTOM + 10, arm_dy=-14)

    @staticmethod
    def _draw_walkway(surface: pygame.Surface, rect: pygame.Rect) -> None:
        pygame.draw.rect(surface, (170, 168, 160), rect, border_radius=2)
        pygame.draw.rect(surface, (140, 138, 132), rect, 1, border_radius=2)
        for y in range(rect.top + 10, rect.bottom, 10):
            pygame.draw.line(surface, (146, 144, 138), (rect.left + 2, y), (rect.right - 2, y), 1)

    @staticmethod
    def _draw_flat_roof_building(shadow_layer: pygame.Surface, decor_layer: pygame.Surface, rect: pygame.Rect) -> None:
        pygame.draw.rect(shadow_layer, (0, 0, 0, 80), rect.move(10, 12), border_radius=4)
        pygame.draw.rect(decor_layer, (198, 200, 204), rect, border_radius=4)
        pygame.draw.rect(decor_layer, (110, 114, 122), rect, 2, border_radius=4)

        inner = rect.inflate(-14, -14)
        pygame.draw.rect(decor_layer, (142, 146, 152), inner, border_radius=2)
        pygame.draw.rect(decor_layer, (118, 122, 128), inner, 1, border_radius=2)

        for sx in (inner.left + 16, inner.left + 68):
            sky = pygame.Rect(sx, inner.top + 16, 40, 32)
            pygame.draw.rect(decor_layer, (82, 128, 164), sky, border_radius=2)
            pygame.draw.line(decor_layer, (145, 192, 224), (sky.left + 5, sky.bottom - 5), (sky.right - 8, sky.top + 5), 3)
            pygame.draw.rect(decor_layer, (70, 76, 84), sky, 2, border_radius=2)

        for ay in (inner.top + 14, inner.top + 54):
            ac = pygame.Rect(inner.right - 40, ay, 28, 26)
            pygame.draw.rect(decor_layer, (0, 0, 0, 50), ac.move(3, 3), border_radius=2)
            pygame.draw.rect(decor_layer, (186, 190, 194), ac, border_radius=2)
            pygame.draw.rect(decor_layer, (96, 102, 108), ac, 1, border_radius=2)
            pygame.draw.circle(decor_layer, (68, 72, 78), ac.center, 8)
            pygame.draw.circle(decor_layer, (110, 116, 124), ac.center, 3)

        core = pygame.Rect(inner.left + 18, inner.bottom - 34, 72, 22)
        pygame.draw.rect(decor_layer, (0, 0, 0, 45), core.move(3, 3), border_radius=2)
        pygame.draw.rect(decor_layer, (166, 170, 176), core, border_radius=2)
        pygame.draw.rect(decor_layer, (108, 112, 120), core, 1, border_radius=2)

    @staticmethod
    def _draw_pitched_house(
        shadow_layer: pygame.Surface,
        decor_layer: pygame.Surface,
        rect: pygame.Rect,
        roof_palette: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    ) -> None:
        top_col, left_col, bottom_col, right_col = roof_palette
        pygame.draw.rect(shadow_layer, (0, 0, 0, 82), rect.move(9, 10), border_radius=3)

        x1, y1 = rect.topleft
        x2, y2 = rect.bottomright
        ridge_inset = min(rect.width, rect.height) // 3
        rx1, ry = x1 + ridge_inset, rect.centery
        rx2 = x2 - ridge_inset

        pygame.draw.polygon(decor_layer, top_col, [(x1, y1), (x2, y1), (rx2, ry), (rx1, ry)])
        pygame.draw.polygon(decor_layer, bottom_col, [(x1, y2), (x2, y2), (rx2, ry), (rx1, ry)])
        pygame.draw.polygon(decor_layer, right_col, [(x1, y1), (rx1, ry), (x1, y2)])
        pygame.draw.polygon(decor_layer, left_col, [(x2, y1), (x2, y2), (rx2, ry)])

        edge_col = (48, 44, 44)
        pygame.draw.rect(decor_layer, edge_col, rect, 2)
        pygame.draw.line(decor_layer, (210, 200, 190), (rx1, ry), (rx2, ry), 3)
        pygame.draw.line(decor_layer, edge_col, (x1, y1), (rx1, ry), 1)
        pygame.draw.line(decor_layer, edge_col, (x1, y2), (rx1, ry), 1)
        pygame.draw.line(decor_layer, edge_col, (x2, y1), (rx2, ry), 1)
        pygame.draw.line(decor_layer, edge_col, (x2, y2), (rx2, ry), 1)

        chimney = pygame.Rect(rx1 + 12, y1 + 14, 14, 14)
        pygame.draw.rect(decor_layer, (0, 0, 0, 55), chimney.move(3, 3))
        pygame.draw.rect(decor_layer, (148, 92, 76), chimney)
        pygame.draw.rect(decor_layer, (76, 48, 42), chimney, 2)
        pygame.draw.rect(decor_layer, (38, 36, 38), chimney.inflate(-6, -6))

    @staticmethod
    def _draw_cafe_patio(
        bg: pygame.Surface,
        shadow_layer: pygame.Surface,
        decor_layer: pygame.Surface,
        rect: pygame.Rect,
    ) -> None:
        pygame.draw.rect(shadow_layer, (0, 0, 0, 55), rect.move(4, 5), border_radius=4)
        pygame.draw.rect(bg, (158, 124, 86), rect, border_radius=4)
        for y in range(rect.top + 6, rect.bottom, 6):
            pygame.draw.line(bg, (132, 102, 68), (rect.left + 2, y), (rect.right - 2, y), 1)
        pygame.draw.rect(bg, (98, 74, 48), rect, 2, border_radius=4)

        kiosk = pygame.Rect(rect.left + 6, rect.top + 6, 56, rect.height - 12)
        pygame.draw.rect(shadow_layer, (0, 0, 0, 65), kiosk.move(5, 6), border_radius=3)
        pygame.draw.rect(decor_layer, (194, 184, 166), kiosk, border_radius=3)
        pygame.draw.rect(decor_layer, (110, 96, 82), kiosk, 2, border_radius=3)
        pygame.draw.rect(decor_layer, (162, 152, 136), kiosk.inflate(-10, -10), border_radius=2)

        umbrellas = [
            (rect.left + 96, rect.centery, (206, 94, 68)),
            (rect.left + 144, rect.centery, (226, 214, 184)),
        ]
        for ux, uy, col in umbrellas:
            pygame.draw.circle(shadow_layer, (0, 0, 0, 60), (ux + 5, uy + 6), 17)
            pygame.draw.circle(decor_layer, col, (ux, uy), 16)
            for ang in range(0, 360, 45):
                rad = math.radians(ang)
                pygame.draw.line(
                    decor_layer,
                    (120, 95, 80, 120),
                    (ux, uy),
                    (ux + math.cos(rad) * 15, uy + math.sin(rad) * 15),
                    1,
                )
            pygame.draw.circle(decor_layer, (90, 75, 65), (ux, uy), 3)

    @staticmethod
    def _draw_hedge(
        shadow_layer: pygame.Surface,
        decor_layer: pygame.Surface,
        rect: pygame.Rect,
        rng: random.Random,
    ) -> None:
        pygame.draw.rect(shadow_layer, (0, 0, 0, 55), rect.move(3, 4), border_radius=5)
        pygame.draw.rect(decor_layer, (42, 88, 38), rect, border_radius=5)
        step = max(6, rect.height - 2)
        for x in range(rect.left + 4, rect.right - 2, step):
            cy = rect.centery + rng.randint(-1, 1)
            r = rect.height // 2 + 1
            pygame.draw.circle(decor_layer, (54, 108, 46), (x, cy), r)
            pygame.draw.circle(decor_layer, (76, 132, 62), (x - 1, cy - 1), max(2, r - 2))

    @staticmethod
    def _draw_bench(
        shadow_layer: pygame.Surface,
        decor_layer: pygame.Surface,
        cx: int,
        cy: int,
        horizontal: bool = True,
    ) -> None:
        w, h = (26, 10) if horizontal else (10, 26)
        r = pygame.Rect(cx - w // 2, cy - h // 2, w, h)
        pygame.draw.rect(shadow_layer, (0, 0, 0, 55), r.move(3, 3), border_radius=2)
        pygame.draw.rect(decor_layer, (148, 102, 58), r, border_radius=2)
        pygame.draw.rect(decor_layer, (78, 56, 36), r, 1, border_radius=2)

    @staticmethod
    def _draw_tree(
        shadow_layer: pygame.Surface,
        decor_layer: pygame.Surface,
        cx: int,
        cy: int,
        radius: int,
        rng: random.Random,
        is_bush: bool = False,
    ) -> None:
        sh_off = 3 if is_bush else 7
        pygame.draw.circle(shadow_layer, (0, 0, 0, 62), (cx + sh_off, cy + sh_off + 1), radius + 1)

        palettes = [
            ((38, 82, 36), (54, 108, 46), (82, 138, 64)),
            ((46, 92, 40), (68, 124, 54), (100, 156, 74)),
            ((56, 94, 42), (78, 120, 54), (112, 152, 74)),
        ]
        dark, mid, light = rng.choice(palettes)

        for _ in range(5):
            ox = rng.randint(-radius // 3, radius // 3)
            oy = rng.randint(-radius // 3, radius // 3)
            pygame.draw.circle(decor_layer, dark, (cx + ox, cy + oy), int(radius * rng.uniform(0.62, 0.85)))
        for _ in range(5):
            ox = rng.randint(-radius // 3, radius // 4)
            oy = rng.randint(-radius // 3, radius // 4)
            pygame.draw.circle(decor_layer, mid, (cx + ox, cy + oy), int(radius * rng.uniform(0.50, 0.72)))
        for _ in range(3):
            ox = rng.randint(-radius // 2, 0)
            oy = rng.randint(-radius // 2, 0)
            pygame.draw.circle(decor_layer, light, (cx + ox, cy + oy), int(radius * rng.uniform(0.32, 0.50)))

    @staticmethod
    def _draw_street_lamp(
        shadow_layer: pygame.Surface,
        decor_layer: pygame.Surface,
        x: int,
        y: int,
        arm_dy: int,
    ) -> None:
        pygame.draw.line(shadow_layer, (0, 0, 0, 50), (x, y), (x + 12, y + arm_dy + 12), 2)
        pygame.draw.circle(decor_layer, (70, 76, 84), (x, y), 4)
        pygame.draw.line(decor_layer, (110, 118, 128), (x, y), (x, y + arm_dy), 2)
        pygame.draw.ellipse(decor_layer, (230, 236, 240), (x - 3, y + arm_dy - 4, 6, 8))
        pygame.draw.ellipse(decor_layer, (90, 96, 104), (x - 3, y + arm_dy - 4, 6, 8), 1)

    @staticmethod
    def _draw_dashed_line(
        surface: pygame.Surface,
        start: tuple[float, float],
        end: tuple[float, float],
        dash_len: float,
        gap_len: float,
        width: int,
        color: tuple[int, int, int] = PAINT_WHITE,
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
            pygame.draw.line(surface, color, p1, p2, width)
            pos += dash_len + gap_len