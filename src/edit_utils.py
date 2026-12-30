"""Stitch trimmed clip segments into a single MP4 via ffmpeg."""

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from consts import CLIP_DIRECTORY
from ffmpeg_utils import has_audio_stream, run_ffmpeg

logger = logging.getLogger(__name__)

SLOWMO_SPEED = 0.5


@dataclass
class EditSegment:
    path: str
    start: float
    end: float
    speed: float = 1.0

    @property
    def duration(self) -> float:
        return self.end - self.start


def _video_filter(i: int, seg: EditSegment) -> str:
    # Half speed => PTS * 2 (frames take twice as long)
    pts_factor = 1.0 / seg.speed
    return (
        f"[{i}:v]trim=start={seg.start}:end={seg.end},"
        f"setpts={pts_factor}*(PTS-STARTPTS)[v{i}]"
    )


def _audio_filter(i: int, seg: EditSegment) -> str:
    # atempo accepts 0.5–2.0; 0.5 speed is within range
    return (
        f"[{i}:a]atrim=start={seg.start}:end={seg.end},"
        f"asetpts=PTS-STARTPTS,atempo={seg.speed}[a{i}]"
    )


def stitch_segments(segments: list[EditSegment]) -> str:
    """Trim and concat segments into a temp MP4. Caller must delete the returned path."""
    if not segments:
        raise ValueError("At least one segment is required")

    for seg in segments:
        if seg.start < 0 or seg.end <= seg.start:
            raise ValueError(f"Invalid range {seg.start}-{seg.end} for {seg.path}")
        if seg.speed <= 0:
            raise ValueError(f"Invalid speed {seg.speed} for {seg.path}")
        if not Path(seg.path).is_file():
            raise FileNotFoundError(f"Clip file not found: {seg.path}")

    n = len(segments)
    keep_audio = all(has_audio_stream(seg.path) for seg in segments)

    output_path = f"{CLIP_DIRECTORY}edit_{uuid.uuid4().hex}.mp4"

    args: list[str] = []
    filter_parts: list[str] = []
    concat_inputs = ""
    for i, seg in enumerate(segments):
        args += ["-i", seg.path]
        filter_parts.append(_video_filter(i, seg))
        concat_inputs += f"[v{i}]"
        if keep_audio:
            filter_parts.append(_audio_filter(i, seg))
            concat_inputs += f"[a{i}]"
    filter_parts.append(
        f"{concat_inputs}concat=n={n}:v=1:a={int(keep_audio)}[outv]"
        + ("[outa]" if keep_audio else "")
    )

    args += [
        "-filter_complex", ";".join(filter_parts),
        "-map", "[outv]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
    ]
    if keep_audio:
        args += ["-map", "[outa]", "-c:a", "aac", "-ac", "1"]
    args.append(output_path)

    logger.info("Stitching %d segments -> %s", n, output_path)
    run_ffmpeg(args)
    return output_path
