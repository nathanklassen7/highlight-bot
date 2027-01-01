"""Thumbnails for the clip list."""

import os

from clip_db import get_clip_by_filename, update_clip_snapshots
from consts import CLIP_DIRECTORY, SNAPSHOT_DIRECTORY
from ffmpeg_utils import get_duration, remove_temp_file, run_ffmpeg

SNAPSHOT_SCALE_WIDTH = 320
SNAPSHOT_QUALITY = 5
SNAPSHOT_INTERVAL = 2


def _capture_snapshot(clip_id, idx, video_path, t):
    snap_name = f"{clip_id}_{idx:03d}.jpg"
    out_path = f"{SNAPSHOT_DIRECTORY}{snap_name}"
    try:
        run_ffmpeg([
            '-ss', str(t),
            '-i', video_path,
            '-frames:v', '1',
            '-vf', f'scale={SNAPSHOT_SCALE_WIDTH}:-1',
            '-q:v', str(SNAPSHOT_QUALITY),
            out_path,
        ])
    except RuntimeError:
        return None
    # ffmpeg succeeds without writing anything when t is past the last frame.
    return snap_name if os.path.exists(out_path) else None


def generate_snapshots(filename):
    """Generate snapshots for a clip, replacing any it already has.

    Writes to the DB twice: once after the first snapshot is produced so the
    UI can show a thumbnail quickly, and once more with the full set.
    """
    clip = get_clip_by_filename(filename)
    if not clip:
        return
    video_path = f"{CLIP_DIRECTORY}{filename}"
    duration = get_duration(video_path)

    snapshots = []
    idx = 1
    t = 0.0
    while t < duration:
        snap_name = _capture_snapshot(clip["id"], idx, video_path, t)
        if snap_name:
            snapshots.append(snap_name)
            if len(snapshots) == 1:
                update_clip_snapshots(filename, snapshots)
        idx += 1
        t += SNAPSHOT_INTERVAL

    still_there = update_clip_snapshots(filename, snapshots)
    # Drop leftovers: the clip was deleted meanwhile, or it used to be longer.
    leftovers = set(clip["snapshots"]) - set(snapshots) if still_there else snapshots
    for snap_name in leftovers:
        remove_temp_file(f"{SNAPSHOT_DIRECTORY}{snap_name}")
