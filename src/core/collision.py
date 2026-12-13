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
    """Najbliższy pojazd przed maską na tym samym pasie poziomym."""
    closest: Vehicle | None = None
    min_gap = float("inf")
    my_lanes = vehicle.occupied_lanes()

    for other in vehicles:
        if other is vehicle:
            continue
        if other.state in ("APPROACHING_VERTICAL", "EXITING_VERTICAL"):
            continue
        if other.direction != vehicle.direction:
            continue
        if not (my_lanes & other.occupied_lanes()):
            continue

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
    """Sprawdza bezpieczną lukę na sąsiednim pasie poziomym."""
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
            if dx - half_sum < front_margin:
                return False
        else:
            dynamic_rear = rear_margin + max(0.0, other.speed - vehicle.speed) * 0.5
            if abs(dx) - half_sum < dynamic_rear:
                return False

    return True


def has_pedestrian_hazard(
    vehicle: Vehicle,
    pedestrians: list[Pedestrian],
    lights_enabled: bool,
    direction_override: int | None = None,
) -> bool:
    """Wykrywa pieszego na głównym przejściu (prawa strona skrzyżowania)."""
    direction = direction_override if direction_override is not None else vehicle.direction
    for ped in pedestrians:
        if ped.crosswalk != "main":
            continue
        if not (CROSSWALK_X_START - 16 <= ped.x <= CROSSWALK_X_END + 16):
            continue

        if lights_enabled:
            if direction == -1:
                if H_ROAD_TOP + 2 <= ped.y <= H_ROAD_MID - 2:
                    return True
            else:
                if H_ROAD_MID + 2 <= ped.y <= H_ROAD_BOTTOM - 2:
                    return True
        else:
            if direction == -1:
                if ped.direction == 1:
                    if H_ROAD_TOP - 24 <= ped.y <= H_ROAD_MID - 4:
                        return True
                else:
                    if H_ROAD_TOP + 4 <= ped.y <= H_ROAD_MID + 22:
                        return True
            else:
                if ped.direction == 1:
                    if H_ROAD_MID - 22 <= ped.y <= H_ROAD_BOTTOM - 4:
                        return True
                else:
                    if H_ROAD_MID + 4 <= ped.y <= H_ROAD_BOTTOM + 24:
                        return True

    return False


def can_pedestrian_enter_carriageway(
    pedestrian: Pedestrian,
    target_upper: bool,
    vehicles: list[Vehicle],
) -> bool:
    """Pieszy na głównym przejściu sprawdza, czy jezdnia jest wolna."""
    target_lanes = {0, 1} if target_upper else {2, 3}
    for v in vehicles:
        if v.state in ("APPROACHING_VERTICAL", "EXITING_VERTICAL"):
            continue
        if v.state == "TURNING":
            # Auto z bocznej ulicy skręcające na wschód w stronę głównej zebry
            if not target_upper and v.exit_h_lane in (2, 3):
                return False
            continue
        if not (v.occupied_lanes() & target_lanes):
            continue

        front_x = v.x + v.direction * (v.length * 0.5)
        rear_x = v.x - v.direction * (v.length * 0.5)
        min_x, max_x = min(front_x, rear_x), max(front_x, rear_x)

        if max_x >= CROSSWALK_X_START - 4 and min_x <= CROSSWALK_X_END + 4:
            return False

        if v.speed < 15.0:
            continue

        stopping_dist = (v.speed * v.speed) / (2.0 * v.decel) + 20.0
        if v.direction == -1 and CROSSWALK_X_END < front_x < CROSSWALK_X_END + stopping_dist:
            return False
        if v.direction == 1 and CROSSWALK_X_START - stopping_dist < front_x < CROSSWALK_X_START:
            return False

    return True


def has_side_pedestrian_hazard(
    crosswalk: str,
    pedestrians: list[Pedestrian],
    lights_enabled: bool,
) -> bool:
    """Sprawdza pieszego na bocznym przejściu ('north' lub 'south')."""
    margin = 4.0 if lights_enabled else 18.0
    for ped in pedestrians:
        if ped.crosswalk != crosswalk:
            continue
        if V_ROAD_LEFT - margin <= ped.x <= V_ROAD_RIGHT + margin:
            return True
    return False


def can_pedestrian_enter_side_crosswalk(crosswalk: str, vehicles: list[Vehicle]) -> bool:
    """Pieszy sprawdza oba pasy bocznej ulicy (auta wyjeżdżające i wjeżdżające)."""
    cw_top, cw_bottom = (
        (NORTH_CROSSWALK_Y_START, NORTH_CROSSWALK_Y_END)
        if crosswalk == "north"
        else (SOUTH_CROSSWALK_Y_START, SOUTH_CROSSWALK_Y_END)
    )
    for v in vehicles:
        if v.state == "TURNING" and v.exit_dir == crosswalk:
            return False

        if v.state in ("EXITING_VERTICAL", "APPROACHING_VERTICAL"):
            v_top = v.y - v.length * 0.5
            v_bottom = v.y + v.length * 0.5

            # Auto fizycznie na zebrze
            if v_bottom >= cw_top - 4.0 and v_top <= cw_bottom + 4.0:
                return False

            # Stojące przed pasami auto ustąpiło pierwszeństwa
            if v.speed < 15.0:
                continue

            stopping = (v.speed * v.speed) / (2.0 * v.decel) + 22.0
            # Wyjazd ze skrzyżowania na północ / wjazd z południa (ruch w górę)
            moving_up = (v.state == "EXITING_VERTICAL" and v.exit_dir == "north") or (
                v.state == "APPROACHING_VERTICAL" and v.entry_side == "south"
            )
            # Wyjazd na południe / wjazd z północy (ruch w dół)
            moving_down = (v.state == "EXITING_VERTICAL" and v.exit_dir == "south") or (
                v.state == "APPROACHING_VERTICAL" and v.entry_side == "north"
            )

            if moving_up and cw_bottom < v_top <= cw_bottom + stopping:
                return False
            if moving_down and cw_top - stopping <= v_bottom < cw_top:
                return False

    return True


def must_yield_at_intersection(
    vehicle: Vehicle,
    vehicles: list[Vehicle],
    pedestrians: list[Pedestrian],
    traffic_lights: TrafficLightController,
) -> bool:
    """Ustępowanie pierwszeństwa dla aut jadących główną drogą poziomą."""
    my_exit = "south" if (vehicle.lane, vehicle.turn_intent) in ((1, "left"), (3, "right")) else "north"

    if has_side_pedestrian_hazard(my_exit, pedestrians, traffic_lights.enabled):
        return True

    opp_signal = traffic_lights.get_vehicle_signal(-vehicle.direction)

    for other in vehicles:
        if other is vehicle:
            continue

        if other.state == "TURNING":
            if other.exit_dir == my_exit or other.entry_side in ("north", "south"):
                return True
            continue

        # Auto z bocznej ulicy właśnie przejeżdża przez środek skrzyżowania
        if other.state == "EXITING_VERTICAL" and H_ROAD_TOP - 25.0 <= other.y <= H_ROAD_BOTTOM + 25.0:
            return True

        if vehicle.turn_intent == "left" and other.direction == -vehicle.direction:
            if other.state in ("DRIVING", "CHANGING_LANE") and other.turn_intent != "left":
                other_front = other.x + other.direction * (other.length * 0.5)
                other_rear = other.x - other.direction * (other.length * 0.5)
                opp_stop = INTERSECTION_STOP_EAST if other.direction == 1 else INTERSECTION_STOP_WEST
                past_stop_line = (other_front > opp_stop + 4.0) if other.direction == 1 else (other_front < opp_stop - 4.0)

                if traffic_lights.enabled and opp_signal != "GREEN" and not past_stop_line:
                    continue

                approach = min(255.0, max(125.0, other.speed * 1.25 + 55.0))
                if vehicle.direction == -1:
                    if other_front >= V_ROAD_LEFT - approach and other_rear <= V_ROAD_RIGHT + 10.0:
                        return True
                else:
                    if other_front <= V_ROAD_RIGHT + approach and other_rear >= V_ROAD_LEFT - 10.0:
                        return True

        if other.state == "EXITING_VERTICAL" and other.exit_dir == my_exit:
            if my_exit == "north" and (H_ROAD_TOP - 95.0) <= other.y <= (H_ROAD_TOP + 20.0):
                return True
            if my_exit == "south" and (H_ROAD_BOTTOM - 20.0) <= other.y <= (H_ROAD_BOTTOM + 95.0):
                return True

    return False


def must_yield_from_side_road(
    vehicle: Vehicle,
    vehicles: list[Vehicle],
    pedestrians: list[Pedestrian],
    traffic_lights: TrafficLightController,
) -> bool:
    """Ustępowanie pierwszeństwa dla aut wyjeżdżających z bocznej ulicy ('north' lub 'south')."""
    # 1. Jeśli wyjeżdżamy na wschód (pasy 2 lub 3), sprawdź główną zebrę
    if vehicle.exit_h_lane in (2, 3) and has_pedestrian_hazard(
        vehicle, pedestrians, traffic_lights.enabled, direction_override=1
    ):
        return True

    # 2. Jeśli jedziemy prosto, sprawdź przeciwległą boczną zebrę
    if vehicle.turn_intent == "straight" and vehicle.exit_dir:
        if has_side_pedestrian_hazard(vehicle.exit_dir, pedestrians, traffic_lights.enabled):
            return True

    for other in vehicles:
        if other is vehicle:
            continue

        # Inne auto właśnie skręca na skrzyżowaniu (pozwól równoczesnym lewoskrętom N/S przy wył. światłach)
        if other.state == "TURNING":
            opposite_side_lefts = (
                vehicle.turn_intent == "left"
                and other.turn_intent == "left"
                and other.entry_side in ("north", "south")
                and other.entry_side != vehicle.entry_side
            )
            if not opposite_side_lefts:
                return True

        # Auto z głównej drogi — przy wyłączonych światłach ma bezwzględne pierwszeństwo;
        # przy włączonych sprawdzamy tylko auta, które już wjechały na skrzyżowanie
        if other.state in ("DRIVING", "CHANGING_LANE"):
            other_front = other.x + other.direction * (other.length * 0.5)
            other_rear = other.x - other.direction * (other.length * 0.5)

            # Czy auto fizycznie znajduje się na skrzyżowaniu?
            in_box = max(other_front, other_rear) >= V_ROAD_LEFT - 18.0 and min(other_front, other_rear) <= V_ROAD_RIGHT + 18.0
            if in_box:
                return True

            if not traffic_lights.enabled:
                # Które jezdnie główne kolidują z naszym manewrem?
                needs_upper = not (vehicle.entry_side == "south" and vehicle.turn_intent == "right")
                needs_lower = not (vehicle.entry_side == "north" and vehicle.turn_intent == "right")
                approach = min(310.0, max(165.0, other.speed * 1.55 + 75.0))

                if needs_upper and other.direction == -1:
                    if other_front <= V_ROAD_RIGHT + approach and other_rear >= V_ROAD_LEFT - 15.0:
                        return True
                if needs_lower and other.direction == 1:
                    if other_front >= V_ROAD_LEFT - approach and other_rear <= V_ROAD_RIGHT + 15.0:
                        return True

            # Czy wylot na docelowy pas poziomy nie jest zakorkowany tuż za łukiem?
            if vehicle.exit_h_lane is not None and vehicle.exit_h_lane in other.occupied_lanes():
                if vehicle.exit_h_lane in (0, 1) and (V_ROAD_LEFT - 105.0) <= other.x <= V_ROAD_LEFT + 15.0:
                    return True
                if vehicle.exit_h_lane in (2, 3) and (V_ROAD_RIGHT - 15.0) <= other.x <= (V_ROAD_RIGHT + 115.0):
                    return True

        # Przy wył. światłach: lewoskręt z bocznej ustępuje autu z przeciwległej bocznej jadącemu prosto/w prawo
        if (
            not traffic_lights.enabled
            and vehicle.turn_intent == "left"
            and other.state == "APPROACHING_VERTICAL"
            and other.entry_side != vehicle.entry_side
            and other.turn_intent != "left"
        ):
            if H_ROAD_TOP - 95.0 <= other.y <= H_ROAD_BOTTOM + 95.0:
                return True

        # Auto kończące przejazd przez środek skrzyżowania na drodze pionowej
        if other.state == "EXITING_VERTICAL":
            if H_ROAD_TOP - 20.0 <= other.y <= H_ROAD_BOTTOM + 20.0:
                if other.exit_dir != vehicle.exit_dir:
                    return True
            if vehicle.turn_intent == "straight" and other.exit_dir == vehicle.exit_dir:
                if vehicle.exit_dir == "north" and (H_ROAD_TOP - 95.0) <= other.y <= (H_ROAD_TOP + 25.0):
                    return True
                if vehicle.exit_dir == "south" and (H_ROAD_BOTTOM - 25.0) <= other.y <= (H_ROAD_BOTTOM + 95.0):
                    return True

    return False


def find_turning_obstacle_horizontal(
    vehicle: Vehicle,
    vehicles: list[Vehicle],
) -> tuple[Vehicle | None, float]:
    """Wykrywa auto skręcające lub przejeżdżające pionowo w poprzek pasa poziomego."""
    closest: Vehicle | None = None
    min_gap = float("inf")

    for other in vehicles:
        if other is vehicle:
            continue
        if other.state not in ("TURNING", "EXITING_VERTICAL", "APPROACHING_VERTICAL"):
            continue
        if other.state == "TURNING":
            if vehicle.turn_intent == "left" and other.turn_intent == "left" and other.direction == -vehicle.direction:
                continue
            if other.direction == vehicle.direction and other.lane != vehicle.lane and other.entry_side in ("top", "bottom"):
                continue

        if abs(other.y - vehicle.y) > (vehicle.width * 0.5 + other.length * 0.48):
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
    """Czujnik 2D dla aut jadących pionowo lub wykonujących skręt."""
    rad = math.radians(vehicle.angle)
    fx = math.cos(rad)
    fy = -math.sin(rad)

    closest: Vehicle | None = None
    min_gap = float("inf")

    for other in vehicles:
        if other is vehicle:
            continue

        # Filtruj tylko pojazdy mogące znaleźć się realnie przed naszym zderzakiem
        if vehicle.state in ("APPROACHING_VERTICAL", "EXITING_VERTICAL"):
            # Ten sam pas pionowy lub auto w poprzek skrzyżowania
            same_stream = (
                other.state in ("APPROACHING_VERTICAL", "EXITING_VERTICAL", "TURNING")
                and abs(other.x - vehicle.x) < (vehicle.width + other.width) * 0.7
            )
            cross_in_box = (
                other.state in ("DRIVING", "CHANGING_LANE")
                and H_ROAD_TOP - 15.0 <= vehicle.y <= H_ROAD_BOTTOM + 15.0
                and abs(other.x - vehicle.x) < (vehicle.width + other.length) * 0.55
            )
            if not (same_stream or cross_in_box):
                continue
        elif vehicle.state == "TURNING":
            # Auto skręcające śledzi swój wylot (pionowy albo docelowy pas poziomy)
            if vehicle.exit_h_lane is not None:
                valid = (
                    vehicle.exit_h_lane in other.occupied_lanes()
                    or (other.state == "TURNING" and other.exit_h_lane == vehicle.exit_h_lane)
                )
            else:
                valid = other.state in ("TURNING", "EXITING_VERTICAL") and other.exit_dir == vehicle.exit_dir
            if not valid:
                continue

        dx = other.x - vehicle.x
        dy = other.y - vehicle.y
        proj = dx * fx + dy * fy
        if proj <= 0:
            continue

        lat = abs(dx * (-fy) + dy * fx)
        lat_limit = (vehicle.width + other.length) * 0.45 if other.state in ("DRIVING", "CHANGING_LANE") and vehicle.state != "TURNING" else (vehicle.width + other.width) * 0.65
        if lat < lat_limit:
            gap = proj - (vehicle.length + other.length) * 0.5
            if gap < min_gap:
                min_gap = gap
                closest = other

    return closest, min_gap