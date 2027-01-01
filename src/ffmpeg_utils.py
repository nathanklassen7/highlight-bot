"""Shared ffmpeg/ffprobe helpers."""

import glob
import logging
import os
import subprocess

from consts import CLIP_DIRECTORY

logger = logging.getLogger(__name__)


def has_audio_stream(path: str) -> bool:
    try:
        result = subprocess.run(
            [
                'ffprobe', '-v', 'quiet', '-select_streams', 'a',
                '-show_entries', 'stream=index', '-of', 'csv=p=0', path,
            ],
            capture_output=True, text=True, check=False,
        )
        return bool(result.stdout.strip())
    except OSError:
        return False


def get_duration(path: str) -> float:
    """Length in seconds, or 0 if it can't be read."""
    result = subprocess.run(
        ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
        capture_output=True, text=True, check=False,
    )
    try:
        return float(result.stdout)
    except ValueError:
        return 0


def run_ffmpeg(args: list[str], timeout: float | None = None):
    """Run ffmpeg. The last argument must be the output file.

    Raises on failure and removes the partial output, which nothing else would
    ever clean up.
    """
    try:
        result = subprocess.run(
            ['ffmpeg', '-y', *args],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
        )
        if result.returncode != 0:
            logger.error("ffmpeg failed: %s", result.stderr)
            raise RuntimeError(f"ffmpeg failed: {result.stderr[-500:] or 'unknown error'}")
    except Exception:
        remove_temp_file(args[-1])
        raise


def remove_temp_file(path: str | None):
    if path and os.path.isfile(path):
        try:
            os.unlink(path)
        except OSError as e:
            logger.error("Failed to delete temp file %s: %s", path, e)


def remove_leftover_temp_files():
    """Delete half-made edits, previews and trims from before a crash or power cut."""
    for pattern in ('edit_*.mp4', 'preview_*.mp4', 'temp_*.mp4'):
        for path in glob.glob(os.path.join(CLIP_DIRECTORY, pattern)):
            remove_temp_file(path)
