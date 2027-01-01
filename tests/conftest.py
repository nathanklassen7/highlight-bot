"""Lets the tests run without a Raspberry Pi.

The hardware modules are replaced before anything from src/ is imported, and
every test runs in its own directory because the app uses relative paths.
"""

import shutil
import subprocess
import sys
import tempfile
import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO = Path(__file__).parent.parent

for name in ("picamera2", "picamera2.encoders", "picamera2.outputs", "RPi", "RPi.GPIO", "gpiozero", "evdev"):
    sys.modules[name] = MagicMock()


def _use_directory(path):
    os.chdir(path)
    for config in ("camera", "audio"):
        shutil.copy(REPO / f"default_{config}_config.json", path)
    os.makedirs("clips/snapshots", exist_ok=True)


# Some modules read their config when they are imported.
_use_directory(tempfile.mkdtemp())

import clip_db  # noqa: E402
import video_utils  # noqa: E402
import web_server  # noqa: E402

os.chdir(REPO)


@pytest.fixture(autouse=True)
def app_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _use_directory(tmp_path)
    shutil.copy("default_camera_config.json", "camera_config.json")

    monkeypatch.setattr(clip_db, "DB_PATH", tmp_path / "clips.db")
    monkeypatch.setattr(clip_db, "_local", clip_db.threading.local())
    clip_db.init_db()

    monkeypatch.setattr(web_server, "CLIPS_DIR", tmp_path / "clips")
    monkeypatch.setattr(web_server, "SNAPSHOTS_DIR", tmp_path / "clips/snapshots")
    return tmp_path


@pytest.fixture
def camera(monkeypatch):
    """A fresh fake camera, closed and not recording."""
    camera = MagicMock(started=False)
    monkeypatch.setattr(video_utils, "Picamera2", MagicMock(return_value=camera))
    monkeypatch.setattr(video_utils, "_picam2", None)
    monkeypatch.setattr(video_utils, "_encoder", None)
    return camera


@pytest.fixture
def make_video():
    def make(path, seconds=3, fps=50, audio=False, args=()):
        inputs = ["-f", "lavfi", "-i", f"testsrc=size=320x180:rate={fps}:duration={seconds}"]
        if audio:
            inputs += ["-f", "lavfi", "-i", f"sine=duration={seconds}"]
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *inputs, "-c:v", "libx264", "-g", "10", *args, str(path)],
            check=True,
        )
    return make


@pytest.fixture
def make_clip(make_video):
    """Add a clip to the database, with a real video if seconds is given."""
    def make(clip_id, seconds=None, created_at=None, snapshots=None):
        filename = f"{clip_id}.mp4"
        if seconds:
            make_video(f"clips/{filename}", seconds)
        else:
            Path(f"clips/{filename}").write_bytes(b"video")
        clip_db.insert_clip(clip_id, filename, created_at=created_at, duration=seconds, snapshots=snapshots)
        return filename
    return make
