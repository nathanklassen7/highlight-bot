import json
import os
from subprocess import check_output
from threading import RLock
import time
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from picamera2.outputs import CircularOutput
from PIL import Image

from json_file import ensure_config

VIDEO_BUFFER_FILE = "buffer.h264"
SNAPSHOT_FILE = "snapshot.jpg"
FRAME_TIMEOUT_S = 10

ensure_config("camera_config.json", "default_camera_config.json")

# The state machine, web server and Slack threads all use the camera. Hold this
# while opening, starting, stopping or reconfiguring it.
camera_lock = RLock()

_picam2 = None
_encoder = None
_cfg = None  # the config the open camera was set up with


class CameraBusyError(RuntimeError):
    """The camera is recording, so it can't be reconfigured."""


def _get_camera():
    global _picam2, _encoder, _cfg
    if _picam2 is None:
        with open("camera_config.json") as f:
            cfg = json.load(f)
        cam = Picamera2()
        try:
            main_size = None
            if "width" in cfg and "height" in cfg:
                main_size = {"size": (cfg["width"], cfg["height"])}
            cam.configure(cam.create_video_configuration(main=main_size, controls=cfg.get("controls", {})))
            encoder = H264Encoder(cfg["bitrate"])
        except Exception:
            cam.close()
            raise
        _picam2, _encoder, _cfg = cam, encoder, cfg
    return _picam2, _encoder


def close_camera():
    """Let go of the camera. The next use opens it again with the saved config."""
    global _picam2, _encoder
    with camera_lock:
        cam, _picam2, _encoder = _picam2, None, None
        if cam is not None:
            cam.close()


def reinitialize_camera():
    with camera_lock:
        if _picam2 is not None and _picam2.started:
            raise CameraBusyError("Stop recording before changing the camera config.")
        close_camera()
        _get_camera()


def start_camera():
    with camera_lock:
        cam, _ = _get_camera()
        cam.start()


def stop_camera():
    with camera_lock:
        if _picam2 is not None:
            _picam2.stop()


def start_recording_video():
    with camera_lock:
        cam, encoder = _get_camera()
        if os.path.exists(VIDEO_BUFFER_FILE):
            os.remove(VIDEO_BUFFER_FILE)
        output = CircularOutput(
            file=VIDEO_BUFFER_FILE,
            buffersize=int(_cfg["fps"] * (_cfg["buffer_duration"] + 1)),
            outputtofile=False,
        )
        cam.start_encoder(encoder, output)


def stop_recording_video():
    with camera_lock:
        if _picam2 is not None:
            _picam2.stop_encoder()


def capture_frame():
    with camera_lock:
        cam, _ = _get_camera()
        was_stopped = not cam.started
        if was_stopped:
            cam.start()
        try:
            frame = cam.capture_array("main", wait=FRAME_TIMEOUT_S)
        except TimeoutError:
            # The abandoned request would otherwise block stop() forever.
            cam.cancel_all_and_flush()
            raise
        finally:
            if was_stopped:
                cam.stop()
        Image.fromarray(frame).convert("RGB").save(SNAPSHOT_FILE)
    return SNAPSHOT_FILE


def capture_video_data():
    with camera_lock:
        video_end_time = time.time()
        stop_recording_video()
    try:
        packet_count = check_output([
            'ffprobe', '-i', VIDEO_BUFFER_FILE,
            '-count_packets',
            '-show_entries', 'stream=nb_read_packets',
            '-v', 'quiet', '-of', 'csv=p=0',
        ]).decode('utf-8').strip()
        if not packet_count or packet_count == 'N/A':
            print("Video buffer not ready (packet count N/A)")
            return 0, 0
        print(f"FPS: {_cfg['fps']}")
        video_duration = float(packet_count) / _cfg["fps"]
        video_start_time = video_end_time - video_duration
        return video_start_time, video_duration
    except Exception as e:
        print(f"Error reading video metadata: {e}")
        return 0, 0
