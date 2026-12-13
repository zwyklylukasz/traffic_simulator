from __future__ import annotations
import math
import random
from typing import TYPE_CHECKING
import pygame

from src.config import (
    WIDTH,
    HEIGHT,
    HORIZONTAL_LANES,
    V_ROAD_LEFT,
    V_ROAD_RIGHT,
    CROSSWALK_STOP_WEST,
    CROSSWALK_STOP_EAST,
    INTERSECTION_STOP_WEST,
    INTERSECTION_STOP_EAST,
    NORTH_CROSSWALK_Y_END,
    SOUTH_CROSSWALK_Y_START,
    VEHICLE_SPECS,
)
from src.core.road_network import TURN_PATHS, TURN_EXIT_DIR
from src.core.collision import (
    find_front_vehicle_horizontal,
    find_turning_obstacle_horizontal,
    is_lane_clear_for_change,
    has_pedestrian_hazard,
    has_side_pedestrian_hazard,
    must_yield_at_intersection,
    find_front_vehicle_2d,
)
from src.ui.sprites import load_or_create_vehicle_sprite, draw_vehicle_lights

if TYPE_CHECKING:
    from src.entities.pedestrian import Pedestrian
    from src.core.traffic_lights import TrafficLightController


class Vehicle:
    def __init__(self, vehicle_id: int, vehicle_type: str, lane: int) -> None:
        self.id = vehicle_id
        self.vehicle_type = vehicle_type
        self.spec = VEHICLE_SPECS[vehicle_type]

        self.length: float = float(self.spec["length"])
        self.width: float = float(self.spec["width"])
        self.max_speed: float = float(self.spec["max_speed"])
        self.accel: float = float(self.spec["accel"])
        self.decel: float = float(self.spec["decel"])

        self.lane: int = lane
        self.target_lane: int = lane
        self.direction: int = -1 if lane in (0, 1) else 1  # -1: zachód, +1: wschód

        # Pozycja startowa (od razu widoczna przy krawędzi drogi)
        self.x: float = (WIDTH - self.length * 0.5 - 8.0) if self.direction == -1 else (self.length * 0.5 + 8.0)
        self.y: float = float(HORIZONTAL_LANES[lane])
        self.angle: float = 180.0 if self.direction == -1 else 0.0
        self.speed: float = self.max_speed * 0.65

        # Losowy wybór kierunku na skrzyżowaniu (50% prosto, 25% w prawo, 25% w lewo)
        self.turn_intent: str = random.choices(["straight", "right", "left"], weights=[0.50, 0.25, 0.25])[0]
        self.state: str = "DRIVING"  # DRIVING | CHANGING_LANE | TURNING | EXITING_VERTICAL

        # Zmiana pasa
        self.lane_change_start_y: float = self.y
        self.lane_change_target_y: float = self.y
        self.lane_change_progress: float = 0.0
        self.lane_change_duration: float = 0.72
        self.lane_change_cooldown: float = 0.4

        # Skręcanie po łuku Béziera
        self.turn_points: list[tuple[float, float]] = []
        self.turn_idx: int = 0
        self.exit_dir: str | None = None
        self.waiting_at_intersection: bool = False

        # Oświetlenie i sprite
        self.base_sprite = load_or_create_vehicle_sprite(vehicle_type)
        # Miękki cień pod pojazdem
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
        if self.state in ("TURNING", "EXITING_VERTICAL"):
            return set()
        return {self.lane}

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
        key = (self.lane, self.turn_intent)
        return TURN_PATHS[key][0][0]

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
        elif self.state == "TURNING":
            self._update_turning(dt, vehicles)
        elif self.state == "EXITING_VERTICAL":
            self._update_vertical(dt, vehicles, pedestrians)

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

        # 1. Czujnik pojazdu przed maską
        front_car, gap = find_front_vehicle_horizontal(self, vehicles)
        safe_gap = 26.0 + self.speed * 0.42

        if front_car is not None and gap < safe_gap + 55.0:
            # Próba wyprzedzenia wolniejszego pojazdu (poza strefą samego skrzyżowania i zebry)
            can_overtake_zone = (self.x > 640 or self.x < 360) and not (780 <= self.x <= 940)
            if (
                self.state == "DRIVING"
                and self.lane_change_cooldown <= 0.0
                and can_overtake_zone
                and front_car.speed < self.max_speed * 0.88
            ):
                adj = self._adjacent_lane()
                if is_lane_clear_for_change(self, adj, vehicles):
                    self._start_lane_change(adj)

            # Dopasowanie prędkości / hamowanie przed autem z przodu
            if gap <= 16.0:
                target_speed = 0.0
            elif gap < safe_gap:
                brake_v = math.sqrt(max(0.0, 2.0 * self.decel * (gap - 14.0)))
                target_speed = min(target_speed, min(front_car.speed, brake_v))
            else:
                target_speed = min(target_speed, front_car.speed + (gap - safe_gap) * 1.4)

        # 2. Przejście dla pieszych
        if has_pedestrian_hazard(self, pedestrians):
            front_bumper = self.x + self.direction * (self.length * 0.5)
            stop_x = CROSSWALK_STOP_WEST if self.direction == -1 else CROSSWALK_STOP_EAST
            dist_to_stop = (stop_x - front_bumper) * self.direction
            if 0.0 < dist_to_stop < 220.0:
                if dist_to_stop <= 10.0:
                    target_speed = 0.0
                else:
                    stop_v = math.sqrt(max(0.0, 2.0 * self.decel * (dist_to_stop - 6.0)))
                    target_speed = min(target_speed, stop_v)

        # 2b. Zabezpieczenie przed autem kończącym skręt w poprzek naszego pasa
        turn_obs, obs_gap = find_turning_obstacle_horizontal(self, vehicles)
        if turn_obs is not None and obs_gap < safe_gap + 40.0:
            if obs_gap <= 14.0:
                target_speed = 0.0
            else:
                obs_v = math.sqrt(max(0.0, 2.0 * self.decel * (obs_gap - 10.0)))
                target_speed = min(target_speed, obs_v)

        # 2c. Sygnalizacja świetlna na skrzyżowaniu
        signal = traffic_lights.get_vehicle_signal(self.direction)
        front_bumper = self.x + self.direction * (self.length * 0.5)
        light_stop_x = INTERSECTION_STOP_WEST if self.direction == -1 else INTERSECTION_STOP_EAST
        dist_to_light = (light_stop_x - front_bumper) * self.direction

        must_stop_for_light = False
        if signal in ("RED", "RED_YELLOW"):
            # Zatrzymaj się tylko jeśli zderzak nie przekroczył jeszcze linii stopu
            if -4.0 < dist_to_light < 245.0:
                must_stop_for_light = True
        elif signal == "YELLOW":
            # Na żółtym hamuj tylko jeśli masz wystarczający dystans do bezpiecznego zatrzymania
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
                in_prep_zone = (615.0 < self.x < 790.0 or self.x > 940.0) if self.direction == -1 else (
                            55.0 < self.x < 365.0)
                if in_prep_zone and self.lane_change_cooldown <= 0.0:
                    if is_lane_clear_for_change(self, req_lane, vehicles):
                        self._start_lane_change(req_lane)

            if self.lane != req_lane:
                missed_turn = (self.x <= 595.0) if self.direction == -1 else (self.x >= 385.0)
                if missed_turn:
                    self.turn_intent = "straight"
            elif self.state == "DRIVING":
                trigger_x = self._turn_trigger_x()
                dist_to_turn = (trigger_x - self.x) * self.direction

                # Linia ustąpienia pierwszeństwa liczona od przedniego zderzaka (auto nie wystaje na skrzyżowanie)
                front_bumper = self.x + self.direction * (self.length * 0.5)
                yield_stop_x = (V_ROAD_RIGHT + 6.0) if self.direction == -1 else (V_ROAD_LEFT - 6.0)
                dist_to_yield = (yield_stop_x - front_bumper) * self.direction

                if -10.0 <= dist_to_turn <= 185.0:
                    self.blinker = self.turn_intent
                    turn_speed = min(self.max_speed, 130.0)
                    target_speed = min(target_speed, turn_speed + max(0.0, dist_to_turn) * 0.45)

                    # Ustępowanie pierwszeństwa tylko dopóki przód auta nie wjechał w głąb skrzyżowania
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

        # 4. Aktualizacja prędkości
        self._apply_acceleration(target_speed, dt)

        # 5. Ruch poziomy + animacja zmiany pasa
        self.x += self.direction * self.speed * dt

        if self.state == "CHANGING_LANE":
            # Kierunkowskaz odpowiadający kierunkowi zmiany pasa
            dy_sign = 1 if self.target_lane > self.lane else -1
            if self.direction == 1:
                self.blinker = "right" if dy_sign > 0 else "left"
            else:
                self.blinker = "left" if dy_sign > 0 else "right"

            step_factor = max(0.35, self.speed / max(1.0, self.max_speed))
            self.lane_change_progress += (dt / self.lane_change_duration) * step_factor
            t = min(1.0, self.lane_change_progress)
            # Płynna interpolacja smoothstep
            smooth_t = t * t * (3.0 - 2.0 * t)
            self.y = self.lane_change_start_y + (self.lane_change_target_y - self.lane_change_start_y) * smooth_t

            # Delikatny obrót nadwozia w trakcie zmiany pasa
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
        self.turn_idx = 1
        self.x, self.y = self.turn_points[0]
        self.state = "TURNING"
        self.waiting_at_intersection = False

    def _update_turning(self, dt: float, vehicles: list[Vehicle]) -> None:
        self.blinker = self.turn_intent
        target_speed = min(self.max_speed, 130.0)

        front_car, gap = find_front_vehicle_2d(self, vehicles)
        if front_car is not None and gap < 45.0:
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
            self.state = "EXITING_VERTICAL"
            self.blinker = None
            self.angle = 90.0 if self.exit_dir == "north" else -90.0

    def _update_vertical(self, dt: float, vehicles: list[Vehicle], pedestrians: list[Pedestrian]) -> None:
        self.blinker = None
        target_speed = self.max_speed

        front_car, gap = find_front_vehicle_2d(self, vehicles)
        safe_gap = 24.0 + self.speed * 0.4
        if front_car is not None and gap < safe_gap:
            if gap <= 14.0:
                target_speed = 0.0
            else:
                target_speed = min(target_speed, min(front_car.speed, math.sqrt(max(0.0, 2.0 * self.decel * (gap - 12.0)))))

        # Bezpiecznik przed pieszym kończącym przejście po bocznej zebrze
        if self.exit_dir and has_side_pedestrian_hazard(self.exit_dir, pedestrians):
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
        margin = self.length + 40.0
        return (
            self.x < -margin
            or self.x > WIDTH + margin
            or self.y < -margin
            or self.y > HEIGHT + margin
        )