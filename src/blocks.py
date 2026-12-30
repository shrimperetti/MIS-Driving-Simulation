BLOCKS: dict[str, list[dict[str, object]]] = {
    "B1": [
        {"event_type": "drift", "side": "left", "drift_magnitude_deg": 12.0, "delay_before_s": 2.5},
        {"event_type": "obstacle", "side": "right", "drift_magnitude_deg": 0.0, "delay_before_s": 3.0},
        {"event_type": "drift", "side": "right", "drift_magnitude_deg": 16.0, "delay_before_s": 2.5},
        {"event_type": "obstacle", "side": "left", "drift_magnitude_deg": 0.0, "delay_before_s": 3.5},
        {"event_type": "drift", "side": "left", "drift_magnitude_deg": 19.0, "delay_before_s": 2.5},
    ],
    "B2": [
        {"event_type": "obstacle", "side": "left", "drift_magnitude_deg": 0.0, "delay_before_s": 3.0},
        {"event_type": "drift", "side": "right", "drift_magnitude_deg": 13.0, "delay_before_s": 2.5},
        {"event_type": "drift", "side": "left", "drift_magnitude_deg": 17.0, "delay_before_s": 3.5},
        {"event_type": "obstacle", "side": "right", "drift_magnitude_deg": 0.0, "delay_before_s": 2.5},
        {"event_type": "drift", "side": "right", "drift_magnitude_deg": 18.0, "delay_before_s": 2.5},
    ],
    "B3": [
        {"event_type": "drift", "side": "right", "drift_magnitude_deg": 11.0, "delay_before_s": 3.5},
        {"event_type": "drift", "side": "left", "drift_magnitude_deg": 18.0, "delay_before_s": 2.5},
        {"event_type": "obstacle", "side": "left", "drift_magnitude_deg": 0.0, "delay_before_s": 2.5},
        {"event_type": "drift", "side": "right", "drift_magnitude_deg": 16.0, "delay_before_s": 3.0},
        {"event_type": "obstacle", "side": "right", "drift_magnitude_deg": 0.0, "delay_before_s": 2.5},
    ],
    "B4": [
        {"event_type": "obstacle", "side": "right", "drift_magnitude_deg": 0.0, "delay_before_s": 2.5},
        {"event_type": "drift", "side": "left", "drift_magnitude_deg": 14.0, "delay_before_s": 3.0},
        {"event_type": "obstacle", "side": "left", "drift_magnitude_deg": 0.0, "delay_before_s": 2.5},
        {"event_type": "drift", "side": "right", "drift_magnitude_deg": 20.0, "delay_before_s": 3.5},
        {"event_type": "drift", "side": "left", "drift_magnitude_deg": 13.0, "delay_before_s": 2.5},
    ],
}