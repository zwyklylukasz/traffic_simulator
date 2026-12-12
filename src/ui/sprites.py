import pygame
from src.config import ASSETS_DIR, VEHICLE_SPECS

_VEHICLE_CACHE: dict[str, pygame.Surface] = {}
_PEDESTRIAN_CACHE: list[pygame.Surface] | None = None


def load_or_create_vehicle_sprite(vehicle_type: str) -> pygame.Surface:
    if vehicle_type in _VEHICLE_CACHE:
        return _VEHICLE_CACHE[vehicle_type]

    spec = VEHICLE_SPECS[vehicle_type]
    length, width = spec["length"], spec["width"]
    img_path = ASSETS_DIR / spec["sprite_file"]

    if img_path.exists():
        img = pygame.image.load(str(img_path)).convert_alpha()
        surf = pygame.transform.smoothscale(img, (length, width))
    else:
        surf = _create_procedural_vehicle(vehicle_type, spec)

    _VEHICLE_CACHE[vehicle_type] = surf
    return surf


def _create_procedural_vehicle(vehicle_type: str, spec: dict) -> pygame.Surface:
    length, width = spec["length"], spec["width"]
    surf = pygame.Surface((length, width), pygame.SRCALPHA)
    body_color = spec["color"]
    accent = spec["accent"]
    glass = (120, 175, 210)
    wheel = (25, 25, 28)

    if vehicle_type == "slow":  # Ciężarówka (Semi)
        # Naczepa
        pygame.draw.rect(surf, body_color, (2, 3, int(length * 0.68), width - 6), border_radius=3)
        pygame.draw.rect(surf, (175, 180, 190), (2, 3, int(length * 0.68), width - 6), 2, border_radius=3)
        # Kabina
        cab_x = int(length * 0.72)
        cab_w = length - cab_x - 2
        pygame.draw.rect(surf, accent, (cab_x, 4, cab_w, width - 8), border_radius=4)
        # Przednia szyba
        pygame.draw.rect(surf, glass, (length - 11, 7, 6, width - 14), border_radius=2)
        # Koła
        for wx in (10, 26, cab_x + 8):
            pygame.draw.rect(surf, wheel, (wx, 0, 10, 4))
            pygame.draw.rect(surf, wheel, (wx, width - 4, 10, 4))
    else:  # SUV / Sport
        # Koła
        for wx in (10, length - 20):
            pygame.draw.rect(surf, wheel, (wx, 0, 11, 4), border_radius=1)
            pygame.draw.rect(surf, wheel, (wx, width - 4, 11, 4), border_radius=1)
        # Nadwozie
        pygame.draw.rect(surf, body_color, (2, 3, length - 4, width - 6), border_radius=7)
        pygame.draw.rect(surf, (20, 20, 25), (2, 3, length - 4, width - 6), 1, border_radius=7)
        # Dach i szyby
        roof_x = int(length * 0.24)
        roof_w = int(length * 0.44)
        pygame.draw.rect(surf, glass, (roof_x - 4, 6, roof_w + 14, width - 12), border_radius=4)
        pygame.draw.rect(surf, body_color, (roof_x + 2, 7, roof_w - 2, width - 14), border_radius=3)
        if vehicle_type == "fast":
            # Paski wyścigowe
            pygame.draw.rect(surf, accent, (4, width // 2 - 3, length - 8, 2))
            pygame.draw.rect(surf, accent, (4, width // 2 + 1, length - 8, 2))

    # Przednie reflektory
    pygame.draw.rect(surf, (255, 250, 205), (length - 4, 5, 3, 5))
    pygame.draw.rect(surf, (255, 250, 205), (length - 4, width - 10, 3, 5))
    return surf


def draw_vehicle_lights(
    base_surf: pygame.Surface,
    braking: bool,
    blinker: str | None,
    blink_on: bool,
) -> pygame.Surface:
    """Nakłada światła stopu i kierunkowskazy na bazową grafikę (skierowaną w prawo)."""
    if not braking and not (blinker and blink_on):
        return base_surf

    surf = base_surf.copy()
    w, h = surf.get_size()

    if braking:
        pygame.draw.rect(surf, (255, 35, 35), (0, 5, 4, 6))
        pygame.draw.rect(surf, (255, 35, 35), (0, h - 11, 4, 6))

    if blinker and blink_on:
        amber = (255, 195, 0)
        if blinker == "left":  # Lewa strona pojazdu = górna krawędź sprite'a skierowanego w prawo
            pygame.draw.circle(surf, amber, (w - 4, 4), 3)
            pygame.draw.circle(surf, amber, (3, 4), 3)
        elif blinker == "right":  # Prawa strona pojazdu = dolna krawędź
            pygame.draw.circle(surf, amber, (w - 4, h - 4), 3)
            pygame.draw.circle(surf, amber, (3, h - 4), 3)

    return surf


def load_or_create_pedestrian_frames() -> list[pygame.Surface]:
    """Zwraca 4 klatki animacji chodu pieszego (klatka 0 to pozycja stojąca)."""
    global _PEDESTRIAN_CACHE
    if _PEDESTRIAN_CACHE is not None:
        return _PEDESTRIAN_CACHE

    frames: list[pygame.Surface] = []
    offsets = [0, 5, 0, -5]  # przesunięcie nóg i ramion w kolejnych fazach kroku

    for idx, step in enumerate(offsets):
        custom_path = ASSETS_DIR / "pedestrians" / f"walk_{idx + 1}.png"
        if custom_path.exists():
            img = pygame.image.load(str(custom_path)).convert_alpha()
            frames.append(pygame.transform.smoothscale(img, (24, 28)))
            continue

        surf = pygame.Surface((24, 28), pygame.SRCALPHA)
        cx, cy = 12, 14

        # Nogi (buty)
        pygame.draw.ellipse(surf, (45, 45, 55), (cx - 7, cy - 3 + step, 6, 9))
        pygame.draw.ellipse(surf, (45, 45, 55), (cx + 1, cy - 3 - step, 6, 9))
        # Ramiona (ruch naprzemienny względem nóg)
        pygame.draw.ellipse(surf, (215, 170, 130), (cx - 10, cy - 3 - step // 2, 5, 8))
        pygame.draw.ellipse(surf, (215, 170, 130), (cx + 5, cy - 3 + step // 2, 5, 8))
        # Tułów (kurtka)
        pygame.draw.ellipse(surf, (60, 125, 200), (cx - 7, cy - 5, 14, 10))
        # Głowa
        pygame.draw.circle(surf, (235, 195, 155), (cx, cy), 5)
        pygame.draw.circle(surf, (65, 45, 30), (cx, cy - 1), 5, width=2)

        frames.append(surf)

    _PEDESTRIAN_CACHE = frames
    return frames