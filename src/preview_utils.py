"""Create highly compressed preview MP4s (360p, 24fps, ultrafast)."""

import logging
import uuid
from pathlib import Path

from consts import CLIP_DIRECTORY
from ffmpeg_utils import has_audio_stream, run_ffmpeg

logger = logging.getLogger(__name__)

PREVIEW_HEIGHT = 360
PREVIEW_FPS = 24
PREVIEW_CRF = 32
PREVIEW_AUDIO_BITRATE = "64k"


def make_clip_preview(input_path: str) -> str:
    """Compress a clip to 360p/24fps with ultrafast preset. Caller deletes path."""
    if not Path(input_path).is_file():
        raise FileNotFoundError(f"Clip file not found: {input_path}")

    output_path = f"{CLIP_DIRECTORY}preview_{uuid.uuid4().hex}.mp4"
    args = [
        "-i", input_path,
        "-vf", f"scale=-2:{PREVIEW_HEIGHT},fps={PREVIEW_FPS}",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", str(PREVIEW_CRF),
    ]
    if has_audio_stream(input_path):
        args += ["-c:a", "aac", "-b:a", PREVIEW_AUDIO_BITRATE, "-ac", "1"]
    else:
        args.append("-an")
    args.append(output_path)

    logger.info("Creating preview: %s", output_path)
    run_ffmpeg(args)
    return output_path
