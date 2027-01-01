import os

from clip_db import delete_clip_record, get_all_clips, get_clip_by_filename
from consts import CLIP_DIRECTORY, SNAPSHOT_DIRECTORY


def delete_clip(clip_name: str):
    clip = get_clip_by_filename(clip_name)
    paths = [os.path.join(SNAPSHOT_DIRECTORY, snap) for snap in (clip["snapshots"] if clip else [])]
    paths.append(os.path.join(CLIP_DIRECTORY, clip_name))
    for path in paths:
        if os.path.exists(path):
            os.remove(path)
    delete_clip_record(clip_name)


def delete_all_clips():
    # One by one, so a clip saved in the meantime keeps its record.
    for clip in get_all_clips():
        delete_clip(clip["filename"])
