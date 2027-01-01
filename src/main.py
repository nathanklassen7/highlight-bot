import logging
import os
import threading
import time

from clip_db import init_db
from consts import CLIP_DIRECTORY, SNAPSHOT_DIRECTORY
from event_bus import EventBus
from ffmpeg_utils import remove_leftover_temp_files
from bluetooth_shutter_controller import BluetoothShutterController
from button_controller import ButtonController
from led_controller import LedController
from network_utils import start_watchdog
from recording_manager import RecordingManager
from state_machine import StateMachine
from web_server import init_web_server

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(name)s %(levelname)s %(message)s'
)


def main():
    time.sleep(1)
    os.makedirs(CLIP_DIRECTORY, exist_ok=True)
    os.makedirs(SNAPSHOT_DIRECTORY, exist_ok=True)
    remove_leftover_temp_files()
    init_db()

    event_bus = EventBus()
    led = LedController()
    recording = RecordingManager(event_bus)
    bt_shutter = BluetoothShutterController(event_bus)
    sm = StateMachine(event_bus, led, recording)
    button = ButtonController(event_bus, lambda: sm.state)

    threading.Thread(target=init_web_server, args=(event_bus, sm), daemon=True).start()
    start_watchdog()

    button.start()
    bt_shutter.start()
    led.start()

    try:
        sm.run()
    except KeyboardInterrupt:
        pass
    finally:
        recording.stop()
        button.cleanup()
        bt_shutter.cleanup()
        led.stop()


if __name__ == '__main__':
    main()
