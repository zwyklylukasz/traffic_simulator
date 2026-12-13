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
    INTERSECTION_STOP_WEST,
    INTERSECTION_STOP_EAST,
    NORTH_CROSSWALK_Y_START,
    NORTH_CROSSWALK_Y_END,
    SOUTH_CROSSWALK_Y_START,
    SOUTH_CROSSWALK_Y_END,
)

if TYPE_CHECKING:
    from src.entities.vehicle import Vehicle
    from src.entities.pedestrian import Pedestrian
    from src.core.traffic_lights import TrafficLightController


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
        if ped.crosswalk != "main":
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


def has_side_pedestrian_hazard(exit_dir: str, pedestrians: list[Pedestrian]) -> bool:
    """Sprawdza, czy pieszy znajduje się fizycznie na asfalcie bocznego przejścia (północ/południe)."""
    for ped in pedestrians:
        if ped.crosswalk != exit_dir:
            continue
        if V_ROAD_LEFT - 6.0 <= ped.x <= V_ROAD_RIGHT + 6.0:
            return True
    return False


def can_pedestrian_enter_side_crosswalk(crosswalk: str, vehicles: list[Vehicle]) -> bool:
    """Bezpiecznik: pieszy na bocznym przejściu nie wchodzi pod auto opuszczające skrzyżowanie."""
    cw_top, cw_bottom = (
        (NORTH_CROSSWALK_Y_START, NORTH_CROSSWALK_Y_END)
        if crosswalk == "north"
        else (SOUTH_CROSSWALK_Y_START, SOUTH_CROSSWALK_Y_END)
    )
    for v in vehicles:
        if v.state == "EXITING_VERTICAL" and v.exit_dir == crosswalk:
            v_top = v.y - v.length * 0.5
            v_bottom = v.y + v.length * 0.5
            # Jeśli auto jest na pasach lub tuż przed nimi (i nie zdąży stanąć)
            if crosswalk == "north":
                if v_top <= cw_bottom + 45.0 and v_bottom >= cw_top - 8.0:
                    return False
            else:
                if v_bottom >= cw_top - 45.0 and v_top <= cw_bottom + 8.0:
                    return False
        elif v.state == "TURNING" and v.exit_dir == crosswalk:
            return False
    return True


def must_yield_at_intersection(
    vehicle: Vehicle,
    vehicles: list[Vehicle],
    pedestrians: list[Pedestrian],
    traffic_lights: TrafficLightController,
) -> bool:
    """Sprawdza realne konflikty na skrzyżowaniu z uwzględnieniem świateł i bocznych przejść."""
    my_exit = "south" if (vehicle.lane, vehicle.turn_intent) in ((1, "left"), (3, "right")) else "north"

    # 1. Jeśli na docelowym bocznym przejściu nadal idzie pieszy, poczekaj przed wjazdem w skręt
    if has_side_pedestrian_hazard(my_exit, pedestrians):
        return True

    opp_signal = traffic_lights.get_vehicle_signal(-vehicle.direction)

    for other in vehicles:
        if other is vehicle:
            continue

        # 2. Inne auto skręca na ten sam wylot
        if other.state == "TURNING":
            if other.exit_dir == my_exit:
                return True
            continue

        # 3. Auto z naprzeciwka (istotne tylko jeśli ma zielone LUB już wjechało za linię stopu na żółtym)
        if vehicle.turn_intent == "left" and other.direction == -vehicle.direction:
            if other.state in ("DRIVING", "CHANGING_LANE") and other.turn_intent != "left":
                other_front = other.x + other.direction * (other.length * 0.5)
                other_rear = other.x - other.direction * (other.length * 0.5)
                opp_stop = INTERSECTION_STOP_EAST if other.direction == 1 else INTERSECTION_STOP_WEST
                past_stop_line = (other_front > opp_stop + 4.0) if other.direction == 1 else (other_front < opp_stop - 4.0)

                if opp_signal != "GREEN" and not past_stop_line:
                    continue

                approach = min(255.0, max(125.0, other.speed * 1.25 + 55.0))
                if vehicle.direction == -1:
                    if other_front >= V_ROAD_LEFT - approach and other_rear <= V_ROAD_RIGHT + 10.0:
                        return True
                else:
                    if other_front <= V_ROAD_RIGHT + approach and other_rear >= V_ROAD_LEFT - 10.0:
                        return True

        # 4. Zablokowany wylot za łukiem
        if other.state == "EXITING_VERTICAL" and other.exit_dir == my_exit:
            if my_exit == "north" and (H_ROAD_TOP - 95.0) <= other.y <= (H_ROAD_TOP + 20.0):
                return True
            if my_exit == "south" and (H_ROAD_BOTTOM - 20.0) <= other.y <= (H_ROAD_BOTTOM + 95.0):
                return True

    return False


def find_turning_obstacle_horizontal(
    vehicle: Vehicle,
    vehicles: list[Vehicle],
) -> tuple[Vehicle | None, float]:
    """Wykrywa auto kończące skręt w poprzek pasa pojazdu jadącego prosto przez skrzyżowanie."""
    closest: Vehicle | None = None
    min_gap = float("inf")

    for other in vehicles:
        if other is vehicle or other.state != "TURNING":
            continue
        # Dwa przeciwne lewoskręty nie wchodzą sobie w drogę
        if vehicle.turn_intent == "left" and other.turn_intent == "left" and other.direction == -vehicle.direction:
            continue
        # Auto skręcające w ten sam kierunek z sąsiedniego pasa (np. prawoskręt z pasa 0 przy jeździe pasem 1)
        if other.direction == vehicle.direction and other.lane != vehicle.lane:
            continue

        # Czy skręcające auto fizycznie nachodzi na wysokość (Y) naszego pasa?
        if abs(other.y - vehicle.y) > (vehicle.width * 0.5 + other.length * 0.42):
            continue

        dx = (other.x - vehicle.x) * vehicle.direction
        if dx <= 0:
            continue

        gap = dx - (vehicle.length * 0.5 + other.length * 0.45)
        if gap < min_gap:
            min_gap = gap
            closest = other

    return closest, min_gap


def find_front_vehicle_2d(
    vehicle: Vehicle,
    vehicles: list[Vehicle],
) -> tuple[Vehicle | None, float]:
    """Czujnik 2D śledzący wyłącznie pojazdy na tym samym wylocie (brak fałszywych zatrzymań przy mijaniu)."""
    rad = math.radians(vehicle.angle)
    fx = math.cos(rad)
    fy = -math.sin(rad)

    closest: Vehicle | None = None
    min_gap = float("inf")

    for other in vehicles:
        if other is vehicle:
            continue
        # Sprawdzaj tylko auta jadące w tym samym kierunku wylotowym
        if other.state not in ("TURNING", "EXITING_VERTICAL") or other.exit_dir != vehicle.exit_dir:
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