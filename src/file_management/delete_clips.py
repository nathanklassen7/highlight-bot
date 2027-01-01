import os

from clip_db import delete_clip_record, get_clip_by_filename
from consts import CLIP_DIRECTORY, SNAPSHOT_DIRECTORY


def delete_clip(clip_name: str):
    clip = get_clip_by_filename(clip_name)
    paths = [os.path.join(SNAPSHOT_DIRECTORY, snap) for snap in (clip["snapshots"] if clip else [])]
    paths.append(os.path.join(CLIP_DIRECTORY, clip_name))
    for path in paths:
        if os.path.exists(path):
            os.remove(path)
    delete_clip_record(clip_name)
