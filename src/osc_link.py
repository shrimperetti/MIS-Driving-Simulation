import threading
import time

from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import BlockingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient

import config


class OscLink:
    """Everything the game exchanges with the Raspberry Pi."""

    # Prepare the two senders to the Pi and the last known wheel value.
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._wheel_value: float | None = None  # last /x received, 0..1 for one turn
        self._center_value = 0.5  # /x value that means "straight ahead"
        self._server: BlockingOSCUDPServer | None = None
        self._client = SimpleUDPClient(config.PI_IP, config.OSC_SEND_PORT)
        self._sound_client = SimpleUDPClient(config.PI_IP, config.SOUND_SEND_PORT)
        self._last_pwms = [0, 0]
        self._last_motor_send_s = 0.0
        self._engine_on = False

    # Wheel

    # Listen for the wheel angle 
    def start(self) -> None:
        if config.OFFLINE_MODE:
            return
        dispatcher = Dispatcher()
        dispatcher.map("/x", self._on_wheel)
        self._server = BlockingOSCUDPServer((config.LISTEN_IP, config.OSC_RECEIVE_PORT), dispatcher)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    # Pi = off and stop listening  
    def stop(self) -> None:
        self.stop_motors()
        self.set_engine_sound(False)
        self.clear_leds()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    # Keep only the last value of the wheel 
    def _on_wheel(self, _address: str, value: float) -> None:
        with self._lock:
            self._wheel_value = float(value)

    # Impossible to launch the game if the wheel is not connected (but we don't know if there is a loss of signal during the game)
    def has_signal(self) -> bool:
        with self._lock:
            return self._wheel_value is not None

    # To calibrate the wheel, you just have to press C and it sets the default position (go ahead)
    def calibrate(self) -> None:
        """Make the current wheel position the straight-ahead position."""
        with self._lock:
            if self._wheel_value is not None:
                self._center_value = self._wheel_value

    # To get the wheel angle in degrees, -90 | 0 | +90 
    def read_steering_deg(self) -> float:
        with self._lock:
            if self._wheel_value is None:
                return 0.0
            offset = self._wheel_value - self._center_value
        angle = (offset * config.IMU_RANGE_DEG + 180.0) % 360.0 - 180.0  # between -180 and 180
        angle *= config.STEERING_SIGN
        return max(-config.STEERING_MAX_DEG, min(config.STEERING_MAX_DEG, angle))

    # Sending

    # Send to the pi the value of a parameter, in order to have physical feedback
    def send_osc(self, address: str, value: int) -> None:
        if config.OFFLINE_MODE:
            print(f"OSC {address} {value}")
            return
        self._client.send_message(address, value)

    # Same but the sound is in another patch so we havve the function twice 
    def send_sound(self, address: str, value: int) -> None:
        if config.OFFLINE_MODE:
            print(f"OSC sound {address} {value}")
            return
        self._sound_client.send_message(address, value)

    # Vibration motors

    # Claude coded function for the motors, hard to code because saturations to fix 
    def set_motor_pwms(self, left_pwm: int, right_pwm: int, force: bool = False) -> None:
        pwms = [max(0, min(config.MOTOR_MAX_PWM, int(pwm))) for pwm in (left_pwm, right_pwm)]
        if "H" not in config.FEEDBACK_CONDITION:
            pwms = [0, 0]

        # A motor that stops is always sent at once, other changes at most HAPTIC_MAX_SEND_HZ times per second
        stops = [pwm == 0 and last != 0 for pwm, last in zip(pwms, self._last_pwms)]
        now_s = time.monotonic()
        too_soon = now_s - self._last_motor_send_s < 1.0 / config.HAPTIC_MAX_SEND_HZ
        if too_soon and not force and not any(stops):
            return

        sent = False
        for index, address in enumerate(("/motor1_pattern1", "/motor2_pattern1")):
            changed = abs(pwms[index] - self._last_pwms[index]) >= config.HAPTIC_MIN_STEP_PWM
            if force or stops[index] or changed:
                self.send_osc(address, pwms[index])
                self._last_pwms[index] = pwms[index]
                sent = True
        if sent:
            self._last_motor_send_s = now_s

    # Stop both motors, when disconnecting or when the game is over because if not it can break my desk 
    def stop_motors(self) -> None:
        self.set_motor_pwms(0, 0, force=True)

    # Crash !!!
    def trigger_collision_vibration(self) -> None:
        self.set_motor_pwms(config.MOTOR_MAX_PWM, config.MOTOR_MAX_PWM, force=True)

    # LEDs: LED1 is green, LED2 is red

    # switch on the led of the color chosen
    def trigger_led(self, color: str) -> None:
        self.send_osc("/LED1_pattern1", config.LED_INTENSITY if color == "green" else 0)
        self.send_osc("/LED2_pattern1", config.LED_INTENSITY if color == "red" else 0)

    # switch off both leds (as only one is working at a time, no problem if we switch off both in any case)
    def clear_leds(self) -> None:
        self.send_osc("/LED1_pattern1", 0)
        self.send_osc("/LED2_pattern1", 0)

    # Sounds, only in conditions with audio

    # Engine sound is on when the car is moving 
    def set_engine_sound(self, active: bool) -> None:
        if "A" not in config.FEEDBACK_CONDITION or active == self._engine_on:
            return
        self._engine_on = active
        self.send_sound("/engine_sound", 1 if active else 0)

    # Crash !!! 
    def trigger_impact_sound(self) -> None:
        if "A" in config.FEEDBACK_CONDITION:
            self.send_sound("/impact_sound", 1)

    # Car off the road ! 
    def trigger_offroad_sound(self) -> None:
        if "A" in config.FEEDBACK_CONDITION:
            self.send_sound("/offroad_sound", 1)
