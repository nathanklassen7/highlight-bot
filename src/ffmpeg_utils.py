"""Shared ffmpeg/ffprobe helpers."""

import logging
import os
import subprocess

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


def run_ffmpeg(args: list[str]):
    """Run ffmpeg, raising RuntimeError with the end of its log on failure."""
    result = subprocess.run(['ffmpeg', '-y', *args], capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("ffmpeg failed: %s", result.stderr)
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-500:] or 'unknown error'}")


def remove_temp_file(path: str | None):
    if path and os.path.isfile(path):
        try:
            os.unlink(path)
        except OSError as e:
            logger.error("Failed to delete temp file %s: %s", path, e)
