import json

import pytest

import camera_config
import video_utils
from json_file import ensure_config


@pytest.mark.parametrize("key,value,stored", [
    ("buffer_duration", "30", 30),
    ("audio_gain", "2.5", 2.5),
])
def test_saves_valid_values(camera, key, value, stored):
    camera_config.update_field(key, value)
    assert camera_config.read_config()[key] == stored


def test_saves_controls(camera):
    camera_config.update_field("AeEnable", "off")
    assert camera_config.read_config()["controls"]["AeEnable"] is False


@pytest.mark.parametrize("key,value", [
    ("buffer_duration", "-5"),
    ("buffer_duration", "0"),
    ("buffer_duration", "2.5"),
    ("buffer_duration", "100000"),
    ("audio_gain", "nan"),
    ("audio_gain", "loud"),
    ("AeEnable", ""),
])
def test_rejects_bad_values(camera, key, value):
    before = camera_config.read_config()
    with pytest.raises(ValueError):
        camera_config.update_field(key, value)
    assert camera_config.read_config() == before


def test_restores_the_config_when_the_camera_refuses_it(camera):
    before = camera_config.read_config()
    camera.configure.side_effect = RuntimeError("Control ExposureTime is not advertised")
    with pytest.raises(RuntimeError):
        camera_config.update_field("ExposureTime", "5000")
    assert camera_config.read_config() == before
    camera.close.assert_called_once()

    camera.configure.side_effect = None
    video_utils.start_camera()
    camera.start.assert_called_once()


def test_does_not_reconfigure_a_running_camera(camera):
    video_utils.start_camera()
    camera.started = True
    with pytest.raises(video_utils.CameraBusyError):
        camera_config.apply_preset(next(iter(camera_config.PRESETS)))
    camera.close.assert_not_called()
    assert camera_config.read_config() == json.load(open("default_camera_config.json"))


def test_snapshot_leaves_a_running_camera_running(camera, monkeypatch):
    monkeypatch.setattr(video_utils, "Image", camera)
    video_utils.capture_frame()
    camera.stop.assert_called_once()

    camera.stop.reset_mock()
    camera.started = True
    video_utils.capture_frame()
    camera.stop.assert_not_called()


@pytest.mark.parametrize("content", [None, "", '{"fps": 5'])
def test_missing_or_truncated_config_is_replaced(app_dir, content):
    config = app_dir / "camera_config.json"
    config.unlink() if content is None else config.write_text(content)
    ensure_config("camera_config.json", "default_camera_config.json")
    assert camera_config.read_config()["fps"] == 50
