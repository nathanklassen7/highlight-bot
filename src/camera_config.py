import json
from json_file import write_json
from video_utils import camera_lock, reinitialize_camera

CONFIG_FILE = "camera_config.json"
DEFAULT_CONFIG_FILE = "default_camera_config.json"

PRESETS = {
    "1080p30":  {"width": 1920, "height": 1080, "fps": 30,  "bitrate": 4000000},
    "1080p50":  {"width": 1920, "height": 1080, "fps": 50,  "bitrate": 7000000},
    "720p60":   {"width": 1280, "height": 720,  "fps": 60,  "bitrate": 6000000},
    "720p90":   {"width": 1280, "height": 720,  "fps": 90,  "bitrate": 9000000},
    "480p120":  {"width": 640,  "height": 480,  "fps": 120, "bitrate": 5000000},
}

# 0 means automatic for ExposureTime and AnalogueGain. The buffer is kept in RAM,
# so its length is capped at what a 2GB Pi can hold at the highest bitrate.
EDITABLE_FIELDS = {
    "buffer_duration": {"label": "Buffer Duration (s)", "type": "int", "min": 1, "max": 120},
    "audio_gain": {"label": "Audio Gain", "type": "float", "min": 0, "max": 100, "reinit_camera": False},
    "ExposureTime": {"label": "Exposure Time (µs)", "type": "int", "min": 0, "max": 1_000_000, "control": True},
    "AnalogueGain": {"label": "Analogue Gain", "type": "float", "min": 0, "max": 64, "control": True},
    "AeEnable": {"label": "Auto Exposure", "type": "bool", "control": True},
}

BOOL_VALUES = {
    "true": True, "1": True, "yes": True, "on": True,
    "false": False, "0": False, "no": False, "off": False,
}


def read_config():
    with open(CONFIG_FILE) as f:
        return json.load(f)


def _save(cfg, reinit_camera=True):
    """Save cfg and reopen the camera with it. Call with camera_lock held.

    If the camera refuses the new config, the old one is put back. Otherwise
    every later attempt to record would fail the same way, even after a reboot.
    """
    previous = read_config()
    write_json(CONFIG_FILE, cfg)
    if reinit_camera:
        try:
            reinitialize_camera()
        except Exception:
            write_json(CONFIG_FILE, previous)
            raise


def reset_config():
    with open(DEFAULT_CONFIG_FILE) as f:
        cfg = json.load(f)
    with camera_lock:
        _save(cfg)
    return cfg


def apply_preset(name):
    if name not in PRESETS:
        raise ValueError(f"Unknown preset: {name}")
    preset = PRESETS[name]
    with camera_lock:
        cfg = read_config()
        cfg.update(preset)
        cfg.setdefault("controls", {})["FrameRate"] = preset["fps"]
        _save(cfg)
    return cfg


def get_current_preset(cfg):
    for name, preset in PRESETS.items():
        if (cfg.get("width") == preset["width"] and
            cfg.get("height") == preset["height"] and
            cfg.get("fps") == preset["fps"]):
            return name
    return None


def _parse_value(field, value):
    label = field["label"]
    if field["type"] == "bool":
        if value.lower() not in BOOL_VALUES:
            raise ValueError(f"{label} must be on or off")
        return BOOL_VALUES[value.lower()]

    is_int = field["type"] == "int"
    try:
        number = int(value) if is_int else float(value)
    except ValueError:
        raise ValueError(f"{label} must be a {'whole ' if is_int else ''}number") from None
    if not field["min"] <= number <= field["max"]:  # also false for nan
        raise ValueError(f"{label} must be between {field['min']} and {field['max']}")
    return number


def update_field(key, value):
    field = EDITABLE_FIELDS[key]
    value = _parse_value(field, value)
    with camera_lock:
        cfg = read_config()
        if field.get("control"):
            cfg.setdefault("controls", {})[key] = value
        else:
            cfg[key] = value
        _save(cfg, field.get("reinit_camera", True))
    return cfg


def get_field_value(cfg, key):
    field = EDITABLE_FIELDS[key]
    if field.get("control"):
        return cfg.get("controls", {}).get(key)
    return cfg.get(key)


def build_config_blocks():
    cfg = read_config()
    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "Camera Configuration"}
        }
    ]

    for key, field in EDITABLE_FIELDS.items():
        value = get_field_value(cfg, key)
        display = str(value) if value is not None else "not set"
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*{field['label']}*\n`{display}`"
            },
            "accessory": {
                "type": "button",
                "text": {"type": "plain_text", "text": "Edit"},
                "action_id": f"config-edit-{key}",
                "value": key,
            }
        })

    blocks.append({"type": "divider"})
    blocks.append({
        "type": "actions",
        "elements": [
            {
                "type": "button",
                "text": {"type": "plain_text", "text": "Reset to Defaults"},
                "action_id": "config-reset",
                "style": "danger",
            },
            {
                "type": "button",
                "text": {"type": "plain_text", "text": "Dismiss"},
                "action_id": "config-dismiss",
            }
        ]
    })

    return blocks
