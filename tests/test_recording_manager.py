from unittest.mock import MagicMock

import pytest

import recording_manager
from event_bus import EventBus, EventType
from recording_manager import RecordingManager


@pytest.fixture
def steps(monkeypatch):
    steps = MagicMock()
    for name in (
        "start_camera", "stop_camera", "close_camera", "start_recording_video", "stop_recording_video",
        "start_recording_audio", "stop_recording_audio", "encode_video", "generate_snapshots",
    ):
        step = getattr(steps, name)
        step.__name__ = name
        monkeypatch.setattr(recording_manager, name, step)
    return steps


def test_stop_releases_the_camera_even_if_the_encoder_fails(steps):
    steps.stop_recording_video.side_effect = RuntimeError
    RecordingManager(EventBus()).stop()
    steps.stop_recording_audio.assert_called_once()
    steps.stop_camera.assert_called_once()


def test_records_video_without_audio(steps):
    steps.start_recording_audio.side_effect = OSError("no jack_capture")
    RecordingManager(EventBus()).start()
    steps.start_recording_video.assert_called_once()


def test_any_encoding_error_is_reported(steps):
    steps.encode_video.side_effect = KeyError("anything")
    bus = EventBus()
    RecordingManager(bus)._encode_worker(1, 1, 1)
    assert bus.wait(timeout=1).type == EventType.ENCODE_FAIL
    steps.generate_snapshots.assert_not_called()
