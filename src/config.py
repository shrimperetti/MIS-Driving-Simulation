LISTEN_IP = "0.0.0.0"  # udp bind address
OSC_RECEIVE_PORT = 3333  # incoming osc port
PI_IP = "192.168.0.1"  # pi destination ip
OSC_SEND_PORT = 2222  # outgoing osc port
SOUND_SEND_PORT = 2223  # sound pd on the pi (MAIN_sound.pd)

OFFLINE_MODE = False  # keyboard + print osc
FEEDBACK_CONDITION = "VAH"  # active modalities
NIGHT_MODE = False  # visibility mask
DEBUG_HUD = False  # extra hud metrics

WINDOW_WIDTH = 1280  # window width px
WINDOW_HEIGHT = 720  # window height px
FPS = 60  # target frame rate

ROAD_WIDTH = 520  # road width px
LANE_COUNT = 3  # lane count
CAR_WIDTH = 44  # car width px
CAR_HEIGHT = 82  # car length px
CAR_SCREEN_Y = 580  # car y position px

SCROLL_SPEED_PX_S = 320.0  # road/obstacle speed
LATERAL_PX_S_PER_HEADING_DEG = 6.8  # lateral speed per deg
STEERING_GAIN = 0.8  # heading rate per deg
MAX_HEADING_DEG = 35.0  # max heading clamp
STEERING_DEADZONE_DEG = 3.0  # steering deadzone
STEERING_MAX_DEG = 90.0  # max steering angle
STEERING_SIGN = 1  # steering sign flip

IMU_RANGE_DEG = 360.0  # the pi sends the imu angle as 0..1 for one turn

KEYBOARD_STEER_RATE_DEG_S = 140.0  # offline steer rate

DRIFT_TOLERANCE_DEG = 1.5  # heading tolerance deg
LANE_RETURN_TOLERANCE_PX = 16.0  # center lane tolerance px
LANE_RETURN_HOLD_S = 0.6  # hold duration s
EVENT_TIMEOUT_S = 6.5  # event timeout s

OBSTACLE_WIDTH = 110  # obstacle width px
OBSTACLE_HEIGHT = 64  # obstacle height px
OBSTACLE_SPAWN_Y = -80  # obstacle spawn y

MOTOR_MIN_PWM = 70  # min motor pwm
MOTOR_MAX_PWM = 255  # max motor pwm
HAPTIC_FULL_SCALE_DEG = 60.0  # full-scale steer deg
HAPTIC_MIN_STEP_PWM = 8  # min pwm delta
HAPTIC_MAX_SEND_HZ = 30.0  # max motor send rate
COLLISION_VIBRATION_S = 0.3  # collision pulse s

LED_DURATION_S = 1.0  # led flash duration s
LED_INTENSITY = 255  # led pwm value
VISIBILITY_RADIUS_PX = 210  # night halo radius px

LOG_DIR = "logs"  # csv output folder