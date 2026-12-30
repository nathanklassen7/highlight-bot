"""Small JSON config files that survive a power cut."""

import json
import logging
import os
import shutil

logger = logging.getLogger(__name__)


def write_json(path: str, data: dict):
    """Replace the file in one step, so nobody ever sees half of it."""
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w") as f:
        json.dump(data, f, indent=4)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


def ensure_config(path: str, default_path: str):
    """Copy the defaults into place if the config is missing or unreadable."""
    try:
        with open(path) as f:
            json.load(f)
    except (FileNotFoundError, ValueError) as e:
        if not isinstance(e, FileNotFoundError):
            logger.error("%s is damaged (%s), going back to the defaults", path, e)
        shutil.copy(default_path, path)
