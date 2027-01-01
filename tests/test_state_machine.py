import json
import threading
import time
from unittest.mock import MagicMock

import pytest

from event_bus import EventBus, EventType, State
from state_machine import StateMachine


@pytest.fixture
def recording():
    return MagicMock()


@pytest.fixture
def machine(recording):
    bus = EventBus()
    sm = StateMachine(bus, MagicMock(), recording)
    sm.bus = bus
    threading.Thread(target=sm.run, daemon=True).start()
    return sm


def wait_for(condition):
    deadline = time.monotonic() + 3
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def test_records_saves_and_stops(machine, recording):
    machine.bus.emit(EventType.BUTTON_SHORT_PRESS)
    wait_for(lambda: machine.state == State.RECORDING)
    machine.bus.emit(EventType.BUTTON_SHORT_PRESS)
    wait_for(lambda: machine.state == State.SAVING)
    recording.capture_and_encode.assert_called_once()
    machine.bus.emit(EventType.ENCODE_OK)
    wait_for(lambda: machine.state == State.RECORDING)
    machine.bus.emit(EventType.BUTTON_LONG_PRESS)
    wait_for(lambda: machine.state == State.IDLE)
    recording.stop.assert_called_once()


def test_failed_start_returns_to_idle_and_can_be_retried(machine, recording):
    recording.start.side_effect = [RuntimeError("no camera"), None]
    machine.bus.emit(EventType.BUTTON_SHORT_PRESS)
    wait_for(lambda: recording.reset.called)
    wait_for(lambda: machine.state == State.IDLE and machine._state_since)
    machine.bus.emit(EventType.BUTTON_SHORT_PRESS)
    wait_for(lambda: machine.state == State.RECORDING)


def test_second_press_while_the_camera_starts_does_not_save_a_clip(machine, recording):
    recording.start.side_effect = lambda: time.sleep(0.3)
    machine.bus.emit(EventType.BUTTON_SHORT_PRESS)
    machine.bus.emit(EventType.BUTTON_SHORT_PRESS)
    wait_for(lambda: machine.state == State.RECORDING)
    time.sleep(0.2)
    assert machine.state == State.RECORDING
    recording.capture_and_encode.assert_not_called()


@pytest.mark.parametrize("hours", [0, -1, float("nan"), float("inf")])
def test_rejects_impossible_timeouts(machine, hours):
    with pytest.raises(ValueError):
        machine.set_inactivity_timeout(hours)


def test_timeout_survives_a_restart(machine):
    machine.set_inactivity_timeout(3)
    assert StateMachine(EventBus(), MagicMock(), MagicMock()).inactivity_timeout == 3 * 3600


@pytest.mark.parametrize("content", ["", "[]", json.dumps({"inactivity_timeout_hours": None})])
def test_damaged_settings_fall_back_to_the_default(app_dir, content):
    (app_dir / "settings.json").write_text(content)
    assert StateMachine(EventBus(), MagicMock(), MagicMock()).inactivity_timeout == 2 * 3600
