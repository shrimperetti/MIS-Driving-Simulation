import csv
from datetime import datetime
from pathlib import Path

import config

EVENT_FIELDNAMES = [
    "participant_id",  # who played, from --participant
    "condition",  # which feedback was on: V, VA, VH or VAH
    "seed",  # the number that set the block order, to replay the same session
    "block_position",  # 1st, 2nd, 3rd or 4th block played
    "block_id",  # which block it was (B1 to B4 in blocks.py)
    "event_in_block",  # 1 to 5, the event number inside the block
    "event_type",  # drift (the car gets pushed) or obstacle (something to dodge)
    "side",  # left or right
    "drift_magnitude_deg",  # how hard the car was pushed, 0 for an obstacle
    "onset_time_s",  # when the event started, in seconds since the session began
    "steering_at_onset_deg",  # where the wheel was when the event started
    "reaction_time_s",  # time until the player first moved the wheel, empty if they never did
    "perturbation_end_time_s",  # time until the event was decided (success, crash, off-road or timeout)
    "lane_return_time_s",  # time until the car was back straight in the middle lane, empty if it never was
    "max_lateral_deviation_px",  # furthest the car got from the middle of the centre lane
    "max_correction_angle_deg",  # biggest wheel angle during the event
    "overshoot_deg",  # how far the car swung to the other side after correcting, 0 if it did not
    "min_obstacle_distance_px",  # closest gap to the obstacle, 0 if hit, empty for a drift
    "outcome",  # success, collision, off_road or timeout
]

# Claude coded it writes one CSV per session in logs/ in order to have a record of the events that happened during the session 
class SessionLogger:
    """Writes one CSV per session in logs/, one row per event."""

    def __init__(self, participant_id: str, seed: int) -> None:
        log_dir = Path(config.LOG_DIR)
        log_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{participant_id}_{config.FEEDBACK_CONDITION}_{timestamp}_events.csv"

        self._events_path = log_dir / filename
        self._events_handle = self._events_path.open("w", newline="", encoding="utf-8")
        self._events_writer = csv.DictWriter(self._events_handle, fieldnames=EVENT_FIELDNAMES)
        self._events_writer.writeheader()
        self._events_handle.flush()

        self.participant_id = participant_id
        self.seed = seed

    def write_event(self, row: dict[str, object]) -> None:
        self._events_writer.writerow(row)
        self._events_handle.flush()

    def close(self) -> None:
        self._events_handle.flush()
        self._events_handle.close()