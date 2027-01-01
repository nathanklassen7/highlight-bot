import logging
import threading
from event_bus import EventBus, EventType
from audio_utils import capture_audio_data, start_recording_audio, stop_recording_audio
from video_utils import (
    capture_video_data, close_camera, start_camera, stop_camera,
    start_recording_video, stop_recording_video,
)
from encoding_utils import encode_video
from snapshots import generate_snapshots

logger = logging.getLogger(__name__)


def _run_all(*steps):
    """Run every step even if an earlier one fails."""
    for step in steps:
        try:
            step()
        except Exception:
            logger.exception("%s failed", step.__name__)


class RecordingManager:
    def __init__(self, event_bus: EventBus):
        self._event_bus = event_bus

    def start(self):
        start_camera()
        self.restart_buffers()

    def stop(self):
        _run_all(stop_recording_video, stop_recording_audio, stop_camera)

    def reset(self):
        """Stop after a failure and close the camera, so the next start opens it afresh."""
        _run_all(stop_recording_video, stop_recording_audio, close_camera)

    def restart_buffers(self):
        """Restart the circular buffers without cycling the camera."""
        start_recording_video()
        # A clip without sound beats no clip.
        _run_all(start_recording_audio)

    def refresh_buffers(self):
        """Stop and restart the circular buffers to prevent long-running encoder issues."""
        stop_recording_video()
        stop_recording_audio()
        self.restart_buffers()

    def capture_and_encode(self):
        """Capture current buffers and encode in a background thread.

        Emits ENCODE_OK or ENCODE_FAIL to the event bus when finished.
        """
        video_start_time, video_duration = capture_video_data()
        audio_start_time = capture_audio_data()

        if video_start_time == 0:
            print("Error capturing video")
            self._event_bus.emit(EventType.ENCODE_FAIL)
            return

        if audio_start_time == 0:
            print("Audio capture failed, saving video without audio")

        threading.Thread(
            target=self._encode_worker,
            args=(audio_start_time, video_start_time, video_duration),
            daemon=True,
        ).start()

    def _encode_worker(self, audio_start_time: float, video_start_time: float, video_duration: float):
        try:
            filename = encode_video(audio_start_time, video_start_time, video_duration)
        except Exception:
            # Always report back: the state machine waits for one of the two events.
            logger.exception("Saving the clip failed")
            self._event_bus.emit(EventType.ENCODE_FAIL)
            return

        print("Converted!")
        self._event_bus.emit(EventType.ENCODE_OK)
        generate_snapshots(filename)
