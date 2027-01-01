import logging
import os
import threading

from clip_db import delete_clip_record, get_clip_by_filename, get_clips
from consts import CLIP_DIRECTORY, SNAPSHOT_DIRECTORY
from ffmpeg_utils import remove_temp_file

logger = logging.getLogger(__name__)

# Held while a clip's file is deleted or replaced. Without it, a trim that ends
# just after a delete would put the file back, and nothing would ever list it.
clip_files_lock = threading.Lock()


def delete_clip(clip_name: str):
    with clip_files_lock:
        clip = get_clip_by_filename(clip_name)
        # The video goes first, so a clip that can't be deleted stays complete.
        path = os.path.join(CLIP_DIRECTORY, clip_name)
        if os.path.exists(path):
            os.remove(path)
        delete_clip_record(clip_name)
        for snap in clip["snapshots"] if clip else []:
            remove_temp_file(os.path.join(SNAPSHOT_DIRECTORY, snap))


def delete_clips(ids: list[str]) -> dict:
    """Delete exactly these clips. One that fails doesn't stop the others."""
    deleted, failed = [], []
    for clip in get_clips(ids):
        try:
            delete_clip(clip["filename"])
            deleted.append(clip["id"])
        except Exception as e:
            logger.exception("Deleting %s failed", clip["filename"])
            failed.append({"id": clip["id"], "error": getattr(e, "strerror", None) or str(e)})
    return {"deleted": deleted, "failed": failed}
