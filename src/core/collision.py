from __future__ import annotations
import math
from typing import TYPE_CHECKING
from src.config import (
    CROSSWALK_X_START,
    CROSSWALK_X_END,
    H_ROAD_TOP,
    H_ROAD_MID,
    H_ROAD_BOTTOM,
    V_ROAD_LEFT,
    V_ROAD_RIGHT,
)

if TYPE_CHECKING:
    from src.entities.vehicle import Vehicle
    from src.entities.pedestrian import Pedestrian


def find_front_vehicle_horizontal(
    vehicle: Vehicle,
    vehicles: list[Vehicle],
) -> tuple[Vehicle | None, float]:
    """Zwraca najbliższy pojazd przed maską na tym samym pasie oraz odstęp zderzak-zderzak."""
    closest: Vehicle | None = None
    min_gap = float("inf")
    my_lanes = vehicle.occupied_lanes()

    for other in vehicles:
        if other is vehicle:
            continue
        if other.state == "EXITING_VERTICAL":
            continue
        if other.direction != vehicle.direction:
            continue
        if not (my_lanes & other.occupied_lanes()):
            continue

        # Odległość wzdłuż kierunku jazdy
        dx = (other.x - vehicle.x) * vehicle.direction
        if dx <= 0:
            continue

        gap = dx - (vehicle.length + other.length) * 0.5
        if gap < min_gap:
            min_gap = gap
            closest = other

    return closest, min_gap


def is_lane_clear_for_change(
    vehicle: Vehicle,
    target_lane: int,
    vehicles: list[Vehicle],
) -> bool:
    """Sprawdza, czy na sąsiednim pasie jest bezpieczna luka (z przodu i z tyłu)."""
    front_margin = vehicle.length * 0.6 + vehicle.speed * 0.45 + 35.0
    rear_margin = vehicle.length * 0.6 + 65.0

    for other in vehicles:
        if other is vehicle:
            continue
        if target_lane not in other.occupied_lanes():
            continue

        dx = (other.x - vehicle.x) * vehicle.direction
        half_sum = (vehicle.length + other.length) * 0.5

        if dx >= 0:
            # Inne auto przed nami na pasie docelowym
            if dx - half_sum < front_margin:
                return False
        else:
            # Inne auto za nami na pasie docelowym (uwzględnij jego prędkość)
            dynamic_rear = rear_margin + max(0.0, other.speed - vehicle.speed) * 0.5
            if abs(dx) - half_sum < dynamic_rear:
                return False

    return True


def has_pedestrian_hazard(vehicle: Vehicle, pedestrians: list[Pedestrian]) -> bool:
    """Sprawdza, czy pieszy wchodzi na jezdnię pojazdu lub po niej idzie (z uwzględnieniem kierunku marszu)."""
    for ped in pedestrians:
        if not (CROSSWALK_X_START - 20 <= ped.x <= CROSSWALK_X_END + 20):
            continue

        if vehicle.direction == -1:  # Górna jezdnia (y: 220..360)
            if ped.direction == 1:
                # Idzie w dół: blokuje od górnego krawężnika, ale jak dojdzie do linii środkowej (356), już zszedł
                if H_ROAD_TOP - 28 <= ped.y <= H_ROAD_MID - 4:
                    return True
            else:
                # Idzie w górę: blokuje od oczekiwania na linii środkowej aż do wejścia na górny chodnik
                if H_ROAD_TOP + 4 <= ped.y <= H_ROAD_MID + 22:
                    return True
        else:  # Dolna jezdnia (y: 360..500)
            if ped.direction == 1:
                # Idzie w dół: blokuje od oczekiwania na linii środkowej aż do zejścia na dolny chodnik
                if H_ROAD_MID - 22 <= ped.y <= H_ROAD_BOTTOM - 4:
                    return True
            else:
                # Idzie w górę: blokuje od dolnego krawężnika aż do dotarcia na linię środkową
                if H_ROAD_MID + 4 <= ped.y <= H_ROAD_BOTTOM + 28:
                    return True

    return False


def can_pedestrian_enter_carriageway(
    pedestrian: Pedestrian,
    target_upper: bool,
    vehicles: list[Vehicle],
) -> bool:
    """Pieszy sprawdza, czy żadne auto nie zajmuje zebry i czy jadące auta zdążą wyhamować."""
    target_lanes = {0, 1} if target_upper else {2, 3}
    for v in vehicles:
        if v.state in ("TURNING", "EXITING_VERTICAL"):
            continue
        if not (v.occupied_lanes() & target_lanes):
            continue

        front_x = v.x + v.direction * (v.length * 0.5)
        rear_x = v.x - v.direction * (v.length * 0.5)
        min_x, max_x = min(front_x, rear_x), max(front_x, rear_x)

        # 1. Auto fizycznie zajmuje pasy (ciaśniejszy margines 4 px, nie łapie aut stojących na linii stopu)
        if max_x >= CROSSWALK_X_START - 4 and min_x <= CROSSWALK_X_END + 4:
            return False

        # 2. Jeśli auto już stoi / prawie stoi przed linią stopu, znaczy że ustąpiło pierwszeństwa
        if v.speed < 15.0:
            continue

        # 3. Jadące auto zbyt blisko zebry, by bezpiecznie wyhamować
        stopping_dist = (v.speed * v.speed) / (2.0 * v.decel) + 20.0
        if v.direction == -1 and CROSSWALK_X_END < front_x < CROSSWALK_X_END + stopping_dist:
            return False
        if v.direction == 1 and CROSSWALK_X_START - stopping_dist < front_x < CROSSWALK_X_START:
            return False

    return True


def must_yield_at_intersection(vehicle: Vehicle, vehicles: list[Vehicle]) -> bool:
    """Logika ustępowania pierwszeństwa przy skręcie w lewo (i ochrona strefy skrzyżowania)."""
    for other in vehicles:
        if other is vehicle:
            continue

        # Jeśli inne auto właśnie skręca przez środek skrzyżowania — poczekaj
        if other.state == "TURNING":
            return True

        if vehicle.turn_intent == "left":
            # Ustąp pierwszeństwa pojazdom z naprzeciwka jadącym prosto lub w prawo
            if other.direction == -vehicle.direction and other.state in ("DRIVING", "CHANGING_LANE"):
                # Jeśli oba auta czekają na skręt w lewo, pierwszeństwo ma auto o niższym ID (brak zakleszczenia)
                if other.turn_intent == "left" and other.waiting_at_intersection and vehicle.id < other.id:
                    continue

                if vehicle.direction == -1:
                    # Skręcamy z górnej jezdni na południe — sprawdzamy auta nadjeżdżające z lewej (wschód)
                    if 210.0 <= other.x <= V_ROAD_RIGHT + 35.0:
                        return True
                else:
                    # Skręcamy z dolnej jezdni na północ — sprawdzamy auta nadjeżdżające z prawej (zachód)
                    if V_ROAD_LEFT - 35.0 <= other.x <= 770.0:
                        return True

        # Sprawdź czy pas wylotowy drogi pionowej nie jest zablokowany tuż za łukiem
        if other.state == "EXITING_VERTICAL":
            target_exit = "south" if (vehicle.lane, vehicle.turn_intent) in ((1, "left"), (3, "right")) else "north"
            if other.exit_dir == target_exit:
                if target_exit == "north" and 130.0 <= other.y <= 320.0:
                    return True
                if target_exit == "south" and 400.0 <= other.y <= 590.0:
                    return True

    return False


def find_front_vehicle_2d(
    vehicle: Vehicle,
    vehicles: list[Vehicle],
) -> tuple[Vehicle | None, float]:
    """Uniwersalny czujnik 2D (dla aut w trakcie skrętu i na drodze pionowej)."""
    rad = math.radians(vehicle.angle)
    fx = math.cos(rad)
    fy = -math.sin(rad)

    closest: Vehicle | None = None
    min_gap = float("inf")

    for other in vehicles:
        if other is vehicle:
            continue

        dx = other.x - vehicle.x
        dy = other.y - vehicle.y
        proj = dx * fx + dy * fy
        if proj <= 0:
            continue

        lat = abs(dx * (-fy) + dy * fx)
        if lat < (vehicle.width + other.width) * 0.65:
            gap = proj - (vehicle.length + other.length) * 0.5
            if gap < min_gap:
                min_gap = gap
                closest = other

    return closest, min_gap