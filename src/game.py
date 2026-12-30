import argparse
from dataclasses import dataclass
import random

import pygame

from blocks import BLOCKS
import config
from logger import SessionLogger
from osc_link import OscLink


@dataclass
class ActiveEvent:
    """The event being played, and what we measure during it (one CSV row)."""

    block_position: int
    block_id: str
    event_in_block: int
    event_type: str  # "drift" or "obstacle"
    side: str  # "left" or "right"
    drift_magnitude_deg: float
    onset_time_s: float
    steering_at_onset_deg: float
    obstacle_x: float = 0.0
    obstacle_y: float = 0.0
    obstacle_active: bool = True  # False once the obstacle was hit or passed
    outcome: str | None = None
    perturbation_end_time_s: float | None = None
    reaction_time_s: float | None = None
    max_lateral_deviation_px: float = 0.0
    max_correction_angle_deg: float = 0.0
    crossed_zero: bool = False  # the car has been back straight once, overshoot counts from then
    overshoot_deg: float = 0.0
    min_obstacle_distance_px: float | None = None
    return_hold_s: float = 0.0  # how long the car has stayed straight in the centre lane
    lane_return_time_s: float | None = None


@dataclass
class GameState:
    """Everything that changes during the session: car, wheel, current block and event, LED."""

    block_order: list[str]
    session_time_s: float = 0.0
    road_scroll_px: float = 0.0
    car_x: float = config.WINDOW_WIDTH / 2.0
    car_heading_deg: float = 0.0
    steering_deg: float = 0.0
    block_index: int = 0
    event_index_in_block: int = 0
    delay_timer_s: float = 0.0  # time left before the next event
    active_event: ActiveEvent | None = None
    collision_vib_end_s: float = 0.0
    led_color: str | None = None
    led_end_s: float = 0.0
    started: bool = False
    block_paused: bool = False
    finished: bool = False


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Multisensory driving simulator")
    parser.add_argument("--participant", required=True, help="Participant ID, e.g. P01")
    parser.add_argument("--condition", choices=["V", "VA", "VH", "VAH"], default=config.FEEDBACK_CONDITION)
    parser.add_argument("--night", action="store_true", help="Night mode")
    parser.add_argument("--offline", action="store_true", help="Keyboard steering, no Raspberry Pi")
    parser.add_argument("--seed", type=int, default=None, help="Block order RNG seed")
    parser.add_argument("--debug", action="store_true", help="Show steering and heading in HUD")
    return parser.parse_args()


# Road geometry

def road_bounds() -> tuple[float, float]:
    left = (config.WINDOW_WIDTH - config.ROAD_WIDTH) / 2.0
    return left, left + config.ROAD_WIDTH


def lane_center_x(lane_index: int) -> float:
    road_left, _ = road_bounds()
    lane_width = config.ROAD_WIDTH / config.LANE_COUNT
    return road_left + (lane_index + 0.5) * lane_width


def center_lane_x() -> float:
    return lane_center_x(config.LANE_COUNT // 2)


def current_lane_x(car_x: float) -> float:
    road_left, _ = road_bounds()
    lane_index = int((car_x - road_left) // (config.ROAD_WIDTH / config.LANE_COUNT))
    return lane_center_x(max(0, min(config.LANE_COUNT - 1, lane_index)))


def car_rect(state: GameState) -> pygame.Rect:
    return pygame.Rect(
        state.car_x - config.CAR_WIDTH / 2.0,
        config.CAR_SCREEN_Y - config.CAR_HEIGHT / 2.0,
        config.CAR_WIDTH,
        config.CAR_HEIGHT,
    )


def obstacle_rect(event: ActiveEvent) -> pygame.Rect:
    return pygame.Rect(
        event.obstacle_x - config.OBSTACLE_WIDTH / 2.0,
        event.obstacle_y - config.OBSTACLE_HEIGHT / 2.0,
        config.OBSTACLE_WIDTH,
        config.OBSTACLE_HEIGHT,
    )


def reset_car_to_center_lane(state: GameState) -> None:
    state.car_x = center_lane_x()
    state.car_heading_deg = 0.0


# Blocks and events

def current_block(state: GameState) -> list[dict[str, object]]:
    return BLOCKS[state.block_order[state.block_index]]


def start_block(state: GameState, osc: OscLink) -> None:
    reset_car_to_center_lane(state)
    state.event_index_in_block = 0
    state.active_event = None
    state.block_paused = False
    state.delay_timer_s = float(current_block(state)[0]["delay_before_s"])
    osc.set_engine_sound(True)


def spawn_event(state: GameState) -> None:
    spec = current_block(state)[state.event_index_in_block]
    event = ActiveEvent(
        block_position=state.block_index + 1,
        block_id=state.block_order[state.block_index],
        event_in_block=state.event_index_in_block + 1,
        event_type=str(spec["event_type"]),
        side=str(spec["side"]),
        drift_magnitude_deg=float(spec["drift_magnitude_deg"]),
        onset_time_s=state.session_time_s,
        steering_at_onset_deg=state.steering_deg,
    )
    if event.event_type == "drift":
        # The car is suddenly turned to one side
        push = event.drift_magnitude_deg if event.side == "right" else -event.drift_magnitude_deg
        state.car_heading_deg = clamp(state.car_heading_deg + push, config.MAX_HEADING_DEG)
    else:
        # An obstacle appears at the top of the screen, in the car's lane
        event.obstacle_x = current_lane_x(state.car_x)
        event.obstacle_y = float(config.OBSTACLE_SPAWN_Y)
    state.active_event = event


def flash_led(state: GameState, osc: OscLink, color: str) -> None:
    state.led_color = color
    state.led_end_s = state.session_time_s + config.LED_DURATION_S
    osc.trigger_led(color)


def finish_perturbation(state: GameState, osc: OscLink, outcome: str) -> None:
    """Decide the result of the event: success, collision, off_road or timeout."""
    event = state.active_event
    if event is None or event.outcome is not None:
        return
    event.outcome = outcome
    event.perturbation_end_time_s = state.session_time_s - event.onset_time_s
    flash_led(state, osc, "green" if outcome == "success" else "red")


def rounded(value: float | None, digits: int) -> float | str:
    return "" if value is None else round(value, digits)


def finalize_event_log(state: GameState, osc: OscLink, logger: SessionLogger) -> None:
    """Write the CSV row, then go to the next event or pause at the end of the block."""
    event = state.active_event
    if event is None or event.outcome is None:
        return

    logger.write_event({
        "participant_id": logger.participant_id,
        "condition": config.FEEDBACK_CONDITION,
        "seed": logger.seed,
        "block_position": event.block_position,
        "block_id": event.block_id,
        "event_in_block": event.event_in_block,
        "event_type": event.event_type,
        "side": event.side,
        "drift_magnitude_deg": round(event.drift_magnitude_deg, 2),
        "onset_time_s": round(event.onset_time_s, 3),
        "steering_at_onset_deg": round(event.steering_at_onset_deg, 2),
        "reaction_time_s": rounded(event.reaction_time_s, 3),
        "perturbation_end_time_s": rounded(event.perturbation_end_time_s, 3),
        "lane_return_time_s": rounded(event.lane_return_time_s, 3),
        "max_lateral_deviation_px": round(event.max_lateral_deviation_px, 1),
        "max_correction_angle_deg": round(event.max_correction_angle_deg, 2),
        "overshoot_deg": round(event.overshoot_deg, 2),
        "min_obstacle_distance_px": rounded(event.min_obstacle_distance_px, 1),
        "outcome": event.outcome,
    })

    state.active_event = None
    state.event_index_in_block += 1
    if state.event_index_in_block < len(current_block(state)):
        state.delay_timer_s = float(current_block(state)[state.event_index_in_block]["delay_before_s"])
        return

    osc.stop_motors()
    osc.set_engine_sound(False)
    osc.clear_leds()
    state.led_color = None
    state.block_index += 1
    if state.block_index >= len(state.block_order):
        state.finished = True
    else:
        state.block_paused = True


def update_active_event(state: GameState, osc: OscLink, logger: SessionLogger, dt_s: float) -> None:
    event = state.active_event
    if event is None:
        return

    # Measures
    lateral_offset = abs(state.car_x - center_lane_x())
    event.max_lateral_deviation_px = max(event.max_lateral_deviation_px, lateral_offset)
    event.max_correction_angle_deg = max(event.max_correction_angle_deg, abs(state.steering_deg))
    moved_wheel = abs(state.steering_deg - event.steering_at_onset_deg) > config.STEERING_DEADZONE_DEG
    if event.reaction_time_s is None and moved_wheel:
        event.reaction_time_s = state.session_time_s - event.onset_time_s
    if event.crossed_zero and abs(state.car_heading_deg) > config.DRIFT_TOLERANCE_DEG:
        drift_direction = 1.0 if event.side == "right" else -1.0
        if event.event_type == "obstacle" or state.car_heading_deg * drift_direction < 0.0:
            event.overshoot_deg = max(event.overshoot_deg, abs(state.car_heading_deg))

    # Obstacle: move it down, then detect a hit or a pass
    if event.event_type == "obstacle" and event.obstacle_active:
        event.obstacle_y += config.SCROLL_SPEED_PX_S * dt_s
        car, obstacle = car_rect(state), obstacle_rect(event)
        if car.bottom >= obstacle.top and car.top <= obstacle.bottom:
            edge_gap = max(0.0, obstacle.left - car.right, car.left - obstacle.right)
            if event.min_obstacle_distance_px is None or edge_gap < event.min_obstacle_distance_px:
                event.min_obstacle_distance_px = edge_gap
        if car.colliderect(obstacle):
            event.obstacle_active = False
            event.min_obstacle_distance_px = 0.0
            osc.trigger_impact_sound()
            if "H" in config.FEEDBACK_CONDITION:
                state.collision_vib_end_s = state.session_time_s + config.COLLISION_VIBRATION_S
                osc.trigger_collision_vibration()
            finish_perturbation(state, osc, "collision")
        elif obstacle.top > car.bottom:
            event.obstacle_active = False
            finish_perturbation(state, osc, "success")

    # Return to the centre lane: a drift succeeds when it happens, an obstacle waits for it
    waiting_for_return = (event.event_type == "drift") == (event.outcome is None)
    if waiting_for_return:
        in_lane = lateral_offset <= config.LANE_RETURN_TOLERANCE_PX
        heading_ok = abs(state.car_heading_deg) <= config.DRIFT_TOLERANCE_DEG
        if in_lane and heading_ok:
            event.return_hold_s += dt_s
            event.crossed_zero = True
        else:
            event.return_hold_s = 0.0
        if event.lane_return_time_s is None and event.return_hold_s >= config.LANE_RETURN_HOLD_S:
            if event.event_type == "drift":
                finish_perturbation(state, osc, "success")
            event.lane_return_time_s = state.session_time_s - event.onset_time_s

    timed_out = state.session_time_s - event.onset_time_s >= config.EVENT_TIMEOUT_S
    if timed_out or (event.outcome is not None and event.lane_return_time_s is not None):
        finish_perturbation(state, osc, "timeout")  # does nothing if the event already has a result
        finalize_event_log(state, osc, logger)


# Wheel, car and feedback

def clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def update_steering(state: GameState, osc: OscLink, dt_s: float) -> None:
    if not config.OFFLINE_MODE:
        state.steering_deg = osc.read_steering_deg()
        return
    keys = pygame.key.get_pressed()
    if keys[pygame.K_LEFT] or keys[pygame.K_RIGHT]:
        direction = -1.0 if keys[pygame.K_LEFT] else 1.0
        state.steering_deg = clamp(
            state.steering_deg + direction * config.KEYBOARD_STEER_RATE_DEG_S * dt_s, config.STEERING_MAX_DEG
        )
    else:
        # Keys released: the wheel comes back to the centre
        state.steering_deg *= 0.85
        if abs(state.steering_deg) < 0.5:
            state.steering_deg = 0.0


def compute_steering_motor_pwms(steering_deg: float) -> tuple[int, int]:
    """Vibrate the motor on the side the wheel is turned, harder for a bigger angle."""
    abs_steer = abs(steering_deg)
    if abs_steer <= config.STEERING_DEADZONE_DEG:
        return 0, 0
    span = max(1e-6, config.HAPTIC_FULL_SCALE_DEG - config.STEERING_DEADZONE_DEG)
    ratio = min(1.0, (abs_steer - config.STEERING_DEADZONE_DEG) / span)
    pwm = int(round(config.MOTOR_MIN_PWM + ratio * (config.MOTOR_MAX_PWM - config.MOTOR_MIN_PWM)))
    return (0, pwm) if steering_deg > 0.0 else (pwm, 0)


def update_haptics(state: GameState, osc: OscLink) -> None:
    playing = state.started and not state.finished and not state.block_paused
    collision_vibrating = state.session_time_s < state.collision_vib_end_s
    if playing and "H" in config.FEEDBACK_CONDITION and not collision_vibrating:
        osc.set_motor_pwms(*compute_steering_motor_pwms(state.steering_deg))


def step_simulation(state: GameState, osc: OscLink, logger: SessionLogger, dt_s: float) -> None:
    """Move the game forward by one frame."""
    if not state.started:
        update_steering(state, osc, dt_s)
        return
    if state.finished or state.block_paused:
        return

    state.session_time_s += dt_s
    state.road_scroll_px = (state.road_scroll_px + config.SCROLL_SPEED_PX_S * dt_s) % 80.0
    update_steering(state, osc, dt_s)

    # The wheel turns the car's heading, the heading moves the car sideways
    if abs(state.steering_deg) > config.STEERING_DEADZONE_DEG:
        effective_steer = state.steering_deg - config.STEERING_DEADZONE_DEG * (1 if state.steering_deg > 0 else -1)
        state.car_heading_deg = clamp(
            state.car_heading_deg + effective_steer * config.STEERING_GAIN * dt_s, config.MAX_HEADING_DEG
        )
    state.car_x += state.car_heading_deg * config.LATERAL_PX_S_PER_HEADING_DEG * dt_s

    road_left, road_right = road_bounds()
    if state.car_x - config.CAR_WIDTH / 2.0 < road_left or state.car_x + config.CAR_WIDTH / 2.0 > road_right:
        reset_car_to_center_lane(state)
        osc.trigger_offroad_sound()
        if state.active_event is None:
            flash_led(state, osc, "red")
        else:
            finish_perturbation(state, osc, "off_road")
            finalize_event_log(state, osc, logger)
        if state.block_paused or state.finished:
            return

    if state.active_event is None:
        state.delay_timer_s -= dt_s
        if state.delay_timer_s <= 0.0:
            spawn_event(state)

    update_active_event(state, osc, logger, dt_s)
    update_haptics(state, osc)

    if state.led_color is not None and state.session_time_s >= state.led_end_s:
        state.led_color = None
        osc.clear_leds()


# Drawing

def draw_message(screen: pygame.Surface, font: pygame.font.Font, message: str) -> None:
    overlay = pygame.Surface((config.WINDOW_WIDTH, config.WINDOW_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 180))
    screen.blit(overlay, (0, 0))
    text = font.render(message, True, (255, 255, 255))
    screen.blit(text, text.get_rect(center=(config.WINDOW_WIDTH / 2.0, config.WINDOW_HEIGHT / 2.0)))


def draw_scene(screen: pygame.Surface, font: pygame.font.Font, state: GameState, has_signal: bool) -> None:
    screen.fill((12, 16, 24) if config.NIGHT_MODE else (48, 96, 56))

    # Road, borders and dashed lane lines
    road_left, road_right = road_bounds()
    road_color = (26, 28, 34) if config.NIGHT_MODE else (68, 70, 76)
    pygame.draw.rect(screen, road_color, (road_left, 0, config.ROAD_WIDTH, config.WINDOW_HEIGHT))
    for border_x in (road_left, road_right):
        pygame.draw.line(screen, (220, 220, 220), (border_x, 0), (border_x, config.WINDOW_HEIGHT), 4)
    lane_width = config.ROAD_WIDTH / config.LANE_COUNT
    for lane_index in range(1, config.LANE_COUNT):
        line_x = road_left + lane_index * lane_width
        dash_y = -80.0 + state.road_scroll_px
        while dash_y < config.WINDOW_HEIGHT:
            pygame.draw.line(screen, (180, 180, 180), (line_x, dash_y), (line_x, dash_y + 40), 2)
            dash_y += 80.0

    event = state.active_event
    if event is not None and event.event_type == "obstacle" and event.obstacle_active:
        pygame.draw.rect(screen, (210, 65, 55), obstacle_rect(event))

    car_surface = pygame.Surface((config.CAR_WIDTH, config.CAR_HEIGHT), pygame.SRCALPHA)
    pygame.draw.rect(car_surface, (70, 165, 235), (0, 0, config.CAR_WIDTH, config.CAR_HEIGHT), border_radius=6)
    pygame.draw.rect(car_surface, (230, 240, 250), (6, 8, config.CAR_WIDTH - 12, 18), border_radius=3)
    rotated_car = pygame.transform.rotate(car_surface, -state.car_heading_deg)
    screen.blit(rotated_car, rotated_car.get_rect(center=(state.car_x, config.CAR_SCREEN_Y)))

    if config.NIGHT_MODE:
        # Dark screen with a halo of light around the car
        mask = pygame.Surface((config.WINDOW_WIDTH, config.WINDOW_HEIGHT), pygame.SRCALPHA)
        mask.fill((5, 7, 12, 225))
        halo_center = (int(state.car_x), int(config.CAR_SCREEN_Y))
        pygame.draw.circle(mask, (0, 0, 0, 0), halo_center, config.VISIBILITY_RADIUS_PX)
        screen.blit(mask, (0, 0))

    total_blocks = len(state.block_order)
    events_per_block = len(BLOCKS[state.block_order[0]])
    display_block = min(state.block_index + 1, total_blocks)
    display_event = min(state.event_index_in_block + 1, events_per_block)
    hud_lines = [f"Block {display_block}/{total_blocks}, event {display_event}/{events_per_block}"]
    if config.DEBUG_HUD:
        hud_lines.append(f"Steer: {state.steering_deg:+.1f} deg")
        hud_lines.append(f"Heading: {state.car_heading_deg:+.1f} deg")
    for index, line in enumerate(hud_lines):
        screen.blit(font.render(line, True, (240, 240, 240)), (20, 20 + index * 28))

    if state.finished:
        draw_message(screen, font, "Session complete. Press ESC or close window.")
    elif state.block_paused:
        draw_message(screen, font, "Block complete. SPACE: continue. ESC: stop.")
    elif not state.started and not has_signal:
        draw_message(screen, font, "No signal from the Pi. Move the steering wheel.")
    elif not state.started:
        draw_message(screen, font, "Hold the wheel straight, press C to calibrate, then SPACE to start.")


def main() -> None:
    args = parse_args()
    config.FEEDBACK_CONDITION = args.condition
    config.NIGHT_MODE = args.night
    config.OFFLINE_MODE = args.offline
    config.DEBUG_HUD = args.debug

    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(1, 10**9)
    block_order = list(BLOCKS.keys())
    random.Random(seed).shuffle(block_order)
    logger = SessionLogger(args.participant, seed)

    pygame.init()
    pygame.display.set_caption("Multisensory Driving Simulator")
    screen = pygame.display.set_mode((config.WINDOW_WIDTH, config.WINDOW_HEIGHT))
    clock = pygame.time.Clock()
    font = pygame.font.SysFont(None, 28)

    osc = OscLink()
    osc.start()
    state = GameState(block_order=block_order)

    running = True
    while running:
        dt_s = clock.tick(config.FPS) / 1000.0
        for pygame_event in pygame.event.get():
            if pygame_event.type == pygame.QUIT:
                running = False
            elif pygame_event.type == pygame.KEYDOWN:
                if pygame_event.key == pygame.K_ESCAPE:
                    running = False
                elif pygame_event.key == pygame.K_c:
                    osc.calibrate()
                elif pygame_event.key == pygame.K_SPACE:
                    if not state.started and (config.OFFLINE_MODE or osc.has_signal()):
                        state.started = True
                        start_block(state, osc)
                    elif state.block_paused and not state.finished:
                        start_block(state, osc)

        step_simulation(state, osc, logger, dt_s)
        draw_scene(screen, font, state, config.OFFLINE_MODE or osc.has_signal())
        pygame.display.flip()

    osc.stop()
    logger.close()
    pygame.quit()


if __name__ == "__main__":
    main()
