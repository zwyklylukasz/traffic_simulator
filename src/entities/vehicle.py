from __future__ import annotations
import math
import random
from typing import TYPE_CHECKING
import pygame

from src.config import (
    WIDTH,
    HEIGHT,
    HORIZONTAL_LANES,
    VERTICAL_LANES,
    H_ROAD_TOP,
    H_ROAD_BOTTOM,
    V_ROAD_LEFT,
    V_ROAD_RIGHT,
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
    VEHICLE_SPECS,
)
from src.core.road_network import TURN_PATHS, TURN_EXIT_DIR, SIDE_TURN_EXIT_LANE
from src.core.collision import (
    find_front_vehicle_horizontal,
    find_turning_obstacle_horizontal,
    is_lane_clear_for_change,
    has_pedestrian_hazard,
    has_side_pedestrian_hazard,
    must_yield_at_intersection,
    must_yield_from_side_road,
    find_front_vehicle_2d,
)
from src.ui.sprites import load_or_create_vehicle_sprite, draw_vehicle_lights

if TYPE_CHECKING:
    from src.entities.pedestrian import Pedestrian
    from src.core.traffic_lights import TrafficLightController


class Vehicle:
    def __init__(
        self,
        vehicle_id: int,
        vehicle_type: str,
        lane: int | None = None,
        entry_side: str = "top",
    ) -> None:
        self.id = vehicle_id
        self.vehicle_type = vehicle_type
        self.entry_side = entry_side  # "top" | "bottom" | "north" | "south"
        self.spec = VEHICLE_SPECS[vehicle_type]

        self.length: float = float(self.spec["length"])
        self.width: float = float(self.spec["width"])
        self.max_speed: float = float(self.spec["max_speed"])
        self.accel: float = float(self.spec["accel"])
        self.decel: float = float(self.spec["decel"])

        # Domyślne wartości dla skrętów i wyjazdów
        self.turn_points: list[tuple[float, float]] = []
        self.turn_idx: int = 0
        self.exit_dir: str | None = None
        self.exit_h_lane: int | None = None
        self.waiting_at_intersection: bool = False
        self.has_passed_intersection: bool = False

        if entry_side in ("top", "bottom"):
            assert lane is not None
            self.lane: int = lane
            self.target_lane: int = lane
            self.direction: int = -1 if lane in (0, 1) else 1
            self.x: float = (WIDTH - self.length * 0.5 - 8.0) if self.direction == -1 else (self.length * 0.5 + 8.0)
            self.y: float = float(HORIZONTAL_LANES[lane])
            self.angle: float = 180.0 if self.direction == -1 else 0.0
            self.speed: float = self.max_speed * 0.65
            self.turn_intent: str = random.choices(["straight", "right", "left"], weights=[0.50, 0.25, 0.25])[0]
            self.state: str = "DRIVING"
        else:
            # Wlot z bocznej ulicy ("north" jedzie w dół, "south" jedzie w górę)
            self.lane = -1
            self.target_lane = -1
            self.direction = 0
            if entry_side == "north":
                self.x = float(VERTICAL_LANES["south"])
                self.y = -self.length * 0.25
                self.angle = -90.0
            else:
                self.x = float(VERTICAL_LANES["north"])
                self.y = float(HEIGHT) + self.length * 0.25
                self.angle = 90.0

            self.speed = self.max_speed * 0.55
            self.turn_intent = random.choices(["straight", "right", "left"], weights=[0.34, 0.33, 0.33])[0]
            self.state = "APPROACHING_VERTICAL"
            if self.turn_intent == "straight":
                self.exit_dir = "south" if entry_side == "north" else "north"
            else:
                self.exit_h_lane = SIDE_TURN_EXIT_LANE[(entry_side, self.turn_intent)]

        # Zmiana pasa
        self.lane_change_start_y: float = self.y
        self.lane_change_target_y: float = self.y
        self.lane_change_progress: float = 0.0
        self.lane_change_duration: float = 0.72
        self.lane_change_cooldown: float = 0.4

        # Oświetlenie, sprite i cień
        self.base_sprite = load_or_create_vehicle_sprite(vehicle_type)
        self.shadow_sprite = pygame.Surface(self.base_sprite.get_size(), pygame.SRCALPHA)
        pygame.draw.rect(
            self.shadow_sprite,
            (0, 0, 0, 75),
            (2, 2, int(self.length) - 4, int(self.width) - 4),
            border_radius=7,
        )
        self.braking: bool = False
        self.blinker: str | None = None
        self.blink_timer: float = 0.0

    def occupied_lanes(self) -> set[int]:
        if self.state == "CHANGING_LANE":
            return {self.lane, self.target_lane}
        if self.state == "DRIVING" and self.lane >= 0:
            return {self.lane}
        return set()

    def demand_group(self) -> str | None:
        """Zwraca nazwę grupy sygnalizacyjnej, jeśli pojazd zbliża się do skrzyżowania lub czeka na światłach."""
        if self.state in ("DRIVING", "CHANGING_LANE") and not self.has_passed_intersection:
            if self.direction == -1 and self.x >= INTERSECTION_STOP_WEST - 12.0:
                return "west"
            if self.direction == 1 and self.x <= INTERSECTION_STOP_EAST + 12.0:
                return "east"
        elif self.state == "APPROACHING_VERTICAL":
            return self.entry_side  # "north" lub "south"
        return None

    def _required_lane_for_turn(self) -> int | None:
        if self.turn_intent == "straight":
            return None
        if self.direction == -1:
            return 0 if self.turn_intent == "right" else 1
        return 3 if self.turn_intent == "right" else 2

    def _adjacent_lane(self) -> int:
        if self.direction == -1:
            return 1 if self.lane == 0 else 0
        return 3 if self.lane == 2 else 2

    def _turn_trigger_x(self) -> float:
        return TURN_PATHS[(self.lane, self.turn_intent)][0][0]

    def update(
        self,
        dt: float,
        vehicles: list[Vehicle],
        pedestrians: list[Pedestrian],
        traffic_lights: TrafficLightController,
    ) -> None:
        self.blink_timer += dt
        if self.lane_change_cooldown > 0.0:
            self.lane_change_cooldown -= dt

        if self.state in ("DRIVING", "CHANGING_LANE"):
            self._update_horizontal(dt, vehicles, pedestrians, traffic_lights)
        elif self.state == "APPROACHING_VERTICAL":
            self._update_approaching_vertical(dt, vehicles, pedestrians, traffic_lights)
        elif self.state == "TURNING":
            self._update_turning(dt, vehicles)
        elif self.state == "EXITING_VERTICAL":
            self._update_vertical(dt, vehicles, pedestrians, traffic_lights)

    def _update_horizontal(
        self,
        dt: float,
        vehicles: list[Vehicle],
        pedestrians: list[Pedestrian],
        traffic_lights: TrafficLightController,
    ) -> None:
        target_speed = self.max_speed
        self.blinker = None
        self.waiting_at_intersection = False

        # Oznacz przejechanie skrzyżowania (dla akomodacyjnej sygnalizacji)
        if not self.has_passed_intersection:
            if (self.direction == -1 and self.x < V_ROAD_LEFT) or (self.direction == 1 and self.x > V_ROAD_RIGHT):
                self.has_passed_intersection = True

        # 1. Czujnik pojazdu przed maską
        front_car, gap = find_front_vehicle_horizontal(self, vehicles)
        safe_gap = 26.0 + self.speed * 0.42

        if front_car is not None and gap < safe_gap + 55.0:
            can_overtake_zone = self.x > 700.0 or self.x < 350.0
            if (
                self.state == "DRIVING"
                and self.lane_change_cooldown <= 0.0
                and can_overtake_zone
                and front_car.speed < self.max_speed * 0.88
            ):
                adj = self._adjacent_lane()
                if is_lane_clear_for_change(self, adj, vehicles):
                    self._start_lane_change(adj)

            if gap <= 16.0:
                target_speed = 0.0
            elif gap < safe_gap:
                brake_v = math.sqrt(max(0.0, 2.0 * self.decel * (gap - 14.0)))
                target_speed = min(target_speed, min(front_car.speed, brake_v))
            else:
                target_speed = min(target_speed, front_car.speed + (gap - safe_gap) * 1.4)

        # 2. Główne przejście dla pieszych
        approaching_main_crosswalk = not (self.direction == 1 and self.turn_intent != "straight")
        if approaching_main_crosswalk and has_pedestrian_hazard(self, pedestrians, traffic_lights.enabled):
            front_bumper = self.x + self.direction * (self.length * 0.5)
            stop_x = CROSSWALK_STOP_WEST if self.direction == -1 else CROSSWALK_STOP_EAST
            dist_to_stop = (stop_x - front_bumper) * self.direction
            if -6.0 < dist_to_stop < 220.0:
                if dist_to_stop <= 10.0:
                    target_speed = 0.0
                else:
                    stop_v = math.sqrt(max(0.0, 2.0 * self.decel * (dist_to_stop - 6.0)))
                    target_speed = min(target_speed, stop_v)

        # 2b. Przeszkoda przecinająca pas na skrzyżowaniu
        turn_obs, obs_gap = find_turning_obstacle_horizontal(self, vehicles)
        if turn_obs is not None and obs_gap < safe_gap + 40.0:
            if obs_gap <= 14.0:
                target_speed = 0.0
            else:
                obs_v = math.sqrt(max(0.0, 2.0 * self.decel * (obs_gap - 10.0)))
                target_speed = min(target_speed, obs_v)

        # 2c. Sygnalizacja świetlna (tylko przed minięciem skrzyżowania)
        front_bumper = self.x + self.direction * (self.length * 0.5)
        must_stop_for_light = False
        if not self.has_passed_intersection:
            signal = traffic_lights.get_vehicle_signal(self.direction)
            light_stop_x = INTERSECTION_STOP_WEST if self.direction == -1 else INTERSECTION_STOP_EAST
            dist_to_light = (light_stop_x - front_bumper) * self.direction

            if signal in ("RED", "RED_YELLOW"):
                if -4.0 < dist_to_light < 245.0:
                    must_stop_for_light = True
            elif signal == "YELLOW":
                min_brake_dist = (self.speed * self.speed) / (2.0 * self.decel) + 6.0
                if max(10.0, min_brake_dist) <= dist_to_light < 245.0:
                    must_stop_for_light = True

            if must_stop_for_light:
                if dist_to_light <= 8.0:
                    target_speed = 0.0
                else:
                    light_v = math.sqrt(max(0.0, 2.0 * self.decel * (dist_to_light - 5.0)))
                    target_speed = min(target_speed, light_v)

        # 3. Przygotowanie do skrętu na skrzyżowaniu
        if self.turn_intent != "straight":
            req_lane = self._required_lane_for_turn()
            if self.state == "DRIVING" and req_lane is not None and self.lane != req_lane:
                in_prep_zone = (700.0 < self.x < 1200.0) if self.direction == -1 else (55.0 < self.x < 355.0)
                if in_prep_zone and self.lane_change_cooldown <= 0.0:
                    if is_lane_clear_for_change(self, req_lane, vehicles):
                        self._start_lane_change(req_lane)

            if self.lane != req_lane:
                missed_turn = (self.x <= 665.0) if self.direction == -1 else (self.x >= 380.0)
                if missed_turn:
                    self.turn_intent = "straight"
            elif self.state == "DRIVING":
                trigger_x = self._turn_trigger_x()
                dist_to_turn = (trigger_x - self.x) * self.direction

                yield_stop_x = INTERSECTION_STOP_WEST if self.direction == -1 else (V_ROAD_LEFT - 8.0)
                dist_to_yield = (yield_stop_x - front_bumper) * self.direction

                if -10.0 <= dist_to_turn <= 225.0:
                    self.blinker = self.turn_intent
                    turn_speed = min(self.max_speed, 130.0)
                    target_speed = min(target_speed, turn_speed + max(0.0, dist_to_turn) * 0.45)

                    if dist_to_yield > -8.0 and (
                        must_stop_for_light
                        or must_yield_at_intersection(self, vehicles, pedestrians, traffic_lights)
                    ):
                        self.waiting_at_intersection = True
                        if dist_to_yield <= 6.0:
                            target_speed = 0.0
                        else:
                            yield_v = math.sqrt(max(0.0, 2.0 * self.decel * (dist_to_yield - 4.0)))
                            target_speed = min(target_speed, yield_v)
                    elif dist_to_turn <= 6.0 and not must_stop_for_light:
                        self._start_turn()
                        return

        # 4. Aktualizacja prędkości i ruchu
        self._apply_acceleration(target_speed, dt)
        self.x += self.direction * self.speed * dt

        if self.state == "CHANGING_LANE":
            dy_sign = 1 if self.target_lane > self.lane else -1
            if self.direction == 1:
                self.blinker = "right" if dy_sign > 0 else "left"
            else:
                self.blinker = "left" if dy_sign > 0 else "right"

            step_factor = max(0.35, self.speed / max(1.0, self.max_speed))
            self.lane_change_progress += (dt / self.lane_change_duration) * step_factor
            t = min(1.0, self.lane_change_progress)
            smooth_t = t * t * (3.0 - 2.0 * t)
            self.y = self.lane_change_start_y + (self.lane_change_target_y - self.lane_change_start_y) * smooth_t

            base_angle = 180.0 if self.direction == -1 else 0.0
            tilt = math.sin(t * math.pi) * 14.0 * (-dy_sign * self.direction)
            self.angle = base_angle + tilt

            if t >= 1.0:
                self.lane = self.target_lane
                self.y = float(HORIZONTAL_LANES[self.lane])
                self.angle = base_angle
                self.state = "DRIVING"
                self.lane_change_cooldown = 0.9
        else:
            self.angle = 180.0 if self.direction == -1 else 0.0

    def _update_approaching_vertical(
        self,
        dt: float,
        vehicles: list[Vehicle],
        pedestrians: list[Pedestrian],
        traffic_lights: TrafficLightController,
    ) -> None:
        """Jazda z bocznej ulicy (północ/południe) w stronę skrzyżowania."""
        dy = 1.0 if self.entry_side == "north" else -1.0
        self.angle = -90.0 if self.entry_side == "north" else 90.0
        self.blinker = self.turn_intent if self.turn_intent != "straight" else None
        self.waiting_at_intersection = False
        target_speed = min(self.max_speed, 145.0) if self.turn_intent != "straight" else self.max_speed

        # 1. Auto przed maską na tym samym pasie pionowym
        front_car, gap = find_front_vehicle_2d(self, vehicles)
        safe_gap = 24.0 + self.speed * 0.42
        if front_car is not None and gap < safe_gap + 40.0:
            if gap <= 14.0:
                target_speed = 0.0
            elif gap < safe_gap:
                target_speed = min(
                    target_speed,
                    min(front_car.speed, math.sqrt(max(0.0, 2.0 * self.decel * (gap - 12.0)))),
                )
            else:
                target_speed = min(target_speed, front_car.speed + (gap - safe_gap) * 1.4)

        front_bumper_y = self.y + dy * (self.length * 0.5)
        stop_y = float(INTERSECTION_STOP_NORTH) if self.entry_side == "north" else float(INTERSECTION_STOP_SOUTH)
        dist_to_stop = (stop_y - front_bumper_y) * dy

        # 2. Pieszy na wlotowej bocznej zebrze
        if has_side_pedestrian_hazard(self.entry_side, pedestrians, traffic_lights.enabled):
            if -6.0 < dist_to_stop < 180.0:
                if dist_to_stop <= 8.0:
                    target_speed = 0.0
                else:
                    target_speed = min(target_speed, math.sqrt(max(0.0, 2.0 * self.decel * (dist_to_stop - 5.0))))

        # 3. Sygnalizacja świetlna dla bocznej ulicy
        signal = traffic_lights.get_vehicle_signal(self.entry_side)
        must_stop_for_light = False
        if signal in ("RED", "RED_YELLOW"):
            if -4.0 < dist_to_stop < 220.0:
                must_stop_for_light = True
        elif signal == "YELLOW":
            min_brake = (self.speed * self.speed) / (2.0 * self.decel) + 6.0
            if max(10.0, min_brake) <= dist_to_stop < 220.0:
                must_stop_for_light = True

        if must_stop_for_light:
            if dist_to_stop <= 8.0:
                target_speed = 0.0
            else:
                target_speed = min(target_speed, math.sqrt(max(0.0, 2.0 * self.decel * (dist_to_stop - 5.0))))

        # 4. Ustąpienie pierwszeństwa przed wejściem na zebrę i skrzyżowanie (nie blokuj zebry!)
        if -6.0 < dist_to_stop < 160.0 and not must_stop_for_light:
            if must_yield_from_side_road(self, vehicles, pedestrians, traffic_lights):
                self.waiting_at_intersection = True
                if dist_to_stop <= 8.0:
                    target_speed = 0.0
                else:
                    target_speed = min(target_speed, math.sqrt(max(0.0, 2.0 * self.decel * (dist_to_stop - 5.0))))

        # 5. Aktualizacja prędkości i pozycji
        self._apply_acceleration(target_speed, dt)
        self.y += dy * self.speed * dt

        # 6. Przejście na skrzyżowanie (na krawędzi H_ROAD_TOP / H_ROAD_BOTTOM)
        entry_y = float(H_ROAD_TOP) if self.entry_side == "north" else float(H_ROAD_BOTTOM)
        reached_box = (self.y >= entry_y) if self.entry_side == "north" else (self.y <= entry_y)
        if reached_box:
            if self.turn_intent == "straight":
                self.state = "EXITING_VERTICAL"
                self.has_passed_intersection = True
                self.blinker = None
            else:
                self._start_side_turn()

    def _start_lane_change(self, target_lane: int) -> None:
        self.state = "CHANGING_LANE"
        self.target_lane = target_lane
        self.lane_change_start_y = self.y
        self.lane_change_target_y = float(HORIZONTAL_LANES[target_lane])
        self.lane_change_progress = 0.0

    def _start_turn(self) -> None:
        key = (self.lane, self.turn_intent)
        self.turn_points = TURN_PATHS[key]
        self.exit_dir = TURN_EXIT_DIR[key]
        self.exit_h_lane = None
        self.turn_idx = 1
        self.x, self.y = self.turn_points[0]
        self.state = "TURNING"
        self.has_passed_intersection = True
        self.waiting_at_intersection = False

    def _start_side_turn(self) -> None:
        key = (self.entry_side, self.turn_intent)
        self.turn_points = TURN_PATHS[key]
        self.exit_h_lane = SIDE_TURN_EXIT_LANE[key]
        self.exit_dir = None
        self.turn_idx = 1
        self.x, self.y = self.turn_points[0]
        self.state = "TURNING"
        self.has_passed_intersection = True
        self.waiting_at_intersection = False

    def _update_turning(self, dt: float, vehicles: list[Vehicle]) -> None:
        self.blinker = self.turn_intent
        target_speed = min(self.max_speed, 130.0)

        front_car, gap = find_front_vehicle_2d(self, vehicles)
        if front_car is not None and gap < 48.0:
            if gap <= 14.0:
                target_speed = 0.0
            else:
                target_speed = min(target_speed, math.sqrt(max(0.0, 2.0 * self.decel * (gap - 12.0))))

        self._apply_acceleration(target_speed, dt)

        move_dist = self.speed * dt
        while move_dist > 0.0 and self.turn_idx < len(self.turn_points):
            tx, ty = self.turn_points[self.turn_idx]
            dx, dy = tx - self.x, ty - self.y
            dist = math.hypot(dx, dy)
            if dist <= 1e-4:
                self.turn_idx += 1
                continue

            self.angle = math.degrees(math.atan2(-dy, dx))
            if move_dist >= dist:
                self.x, self.y = tx, ty
                move_dist -= dist
                self.turn_idx += 1
            else:
                self.x += (dx / dist) * move_dist
                self.y += (dy / dist) * move_dist
                move_dist = 0.0

        if self.turn_idx >= len(self.turn_points):
            self.blinker = None
            if self.exit_h_lane is not None:
                # Zakończenie skrętu z bocznej ulicy na główną jezdnię poziomą
                self.lane = self.exit_h_lane
                self.target_lane = self.exit_h_lane
                self.direction = -1 if self.lane in (0, 1) else 1
                self.y = float(HORIZONTAL_LANES[self.lane])
                self.angle = 180.0 if self.direction == -1 else 0.0
                self.turn_intent = "straight"
                self.exit_h_lane = None
                self.state = "DRIVING"
                self.lane_change_cooldown = 0.8
            else:
                self.state = "EXITING_VERTICAL"
                self.angle = 90.0 if self.exit_dir == "north" else -90.0

    def _update_vertical(
        self,
        dt: float,
        vehicles: list[Vehicle],
        pedestrians: list[Pedestrian],
        traffic_lights: TrafficLightController,
    ) -> None:
        self.blinker = None
        target_speed = self.max_speed

        front_car, gap = find_front_vehicle_2d(self, vehicles)
        safe_gap = 24.0 + self.speed * 0.4
        if front_car is not None and gap < safe_gap:
            if gap <= 14.0:
                target_speed = 0.0
            else:
                target_speed = min(
                    target_speed,
                    min(front_car.speed, math.sqrt(max(0.0, 2.0 * self.decel * (gap - 12.0)))),
                )

        if self.exit_dir and has_side_pedestrian_hazard(self.exit_dir, pedestrians, traffic_lights.enabled):
            if self.exit_dir == "north":
                dist_cw = (self.y - self.length * 0.5) - (NORTH_CROSSWALK_Y_END + 6.0)
            else:
                dist_cw = (SOUTH_CROSSWALK_Y_START - 6.0) - (self.y + self.length * 0.5)
            if -4.0 < dist_cw < 120.0:
                if dist_cw <= 6.0:
                    target_speed = 0.0
                else:
                    target_speed = min(target_speed, math.sqrt(max(0.0, 2.0 * self.decel * (dist_cw - 4.0))))

        self._apply_acceleration(target_speed, dt)
        vy = -1.0 if self.exit_dir == "north" else 1.0
        self.y += vy * self.speed * dt
        self.angle = 90.0 if self.exit_dir == "north" else -90.0

    def _apply_acceleration(self, target_speed: float, dt: float) -> None:
        if self.speed < target_speed:
            self.speed = min(target_speed, self.speed + self.accel * dt)
            self.braking = False
        elif self.speed > target_speed:
            self.speed = max(target_speed, self.speed - self.decel * dt)
            self.braking = (self.speed - target_speed) > 4.0 or target_speed < 5.0
        else:
            self.braking = target_speed < 5.0

    def draw(self, surface: pygame.Surface) -> None:
        rotated_shadow = pygame.transform.rotate(self.shadow_sprite, self.angle)
        shadow_rect = rotated_shadow.get_rect(center=(int(self.x) + 4, int(self.y) + 5))
        surface.blit(rotated_shadow, shadow_rect)

        blink_on = int(self.blink_timer * 4.0) % 2 == 0
        lit_sprite = draw_vehicle_lights(self.base_sprite, self.braking, self.blinker, blink_on)
        rotated = pygame.transform.rotate(lit_sprite, self.angle)
        rect = rotated.get_rect(center=(int(self.x), int(self.y)))
        surface.blit(rotated, rect)

    def is_offscreen(self) -> bool:
        margin = self.length + 45.0
        return (
            self.x < -margin
            or self.x > WIDTH + margin
            or self.y < -margin
            or self.y > HEIGHT + margin
        )