import os
from typing import Callable

from consts import CLIP_DIRECTORY
from file_management.delete_clips import delete_clip
from slack_sdk.errors import SlackApiError


def upload_videos_sequentially(upload_file: Callable, file_names: list[str]):
    for file_name in file_names:
        file_path = os.path.join(CLIP_DIRECTORY, file_name)
        if not os.path.exists(file_path):
            # Without this, one missing file blocks every later collect.
            print(f"{file_name} is missing, removing it from the list")
            delete_clip(file_name)
            continue
        try:
            upload_file(file_name, file_path)
            delete_clip(file_name)
        except SlackApiError as e:
            print(f"Error uploading {file_name}: {e.response['error']}")
            raise
