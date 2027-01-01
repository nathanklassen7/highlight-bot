"""Encoding, thumbnails and deletion, with the real ffmpeg."""

import os
import subprocess

import pytest

import clip_db
from encoding_utils import encode_video
from ffmpeg_utils import get_duration, remove_leftover_temp_files, run_ffmpeg
from file_management.delete_clips import delete_clip
from snapshots import generate_snapshots


def has_audio(path):
    return bool(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path]
    ).strip())


@pytest.fixture
def buffers(make_video):
    make_video("buffer.h264", seconds=3)
    run_ffmpeg(["-f", "lavfi", "-i", "sine=duration=3", "buffer.wav"])


@pytest.mark.parametrize("audio_offset", [0.5, 0, -0.5])
def test_encodes_with_audio_starting_before_or_after_the_video(buffers, audio_offset):
    filename = encode_video(1000 + audio_offset, 1000, 3)
    path = f"clips/{filename}"
    assert has_audio(path)
    assert get_duration(path) == pytest.approx(3, abs=0.6)
    assert clip_db.get_clip_by_filename(filename)["duration"] == 3


def test_encodes_without_audio(buffers):
    assert not has_audio(f"clips/{encode_video(0, 1000, 3)}")


def test_failed_encode_leaves_nothing_behind():
    open("buffer.h264", "wb").close()
    with pytest.raises(RuntimeError):
        encode_video(0, 1000, 3)
    assert os.listdir("clips") == ["snapshots"]
    assert clip_db.get_all_clips() == []


def test_regenerating_thumbnails_replaces_the_old_ones(make_clip):
    filename = make_clip("aaaaaaaa", seconds=3, snapshots=["aaaaaaaa_009.jpg"])
    open("clips/snapshots/aaaaaaaa_009.jpg", "w").close()
    generate_snapshots(filename)
    snapshots = clip_db.get_clip_by_filename(filename)["snapshots"]
    assert snapshots == ["aaaaaaaa_001.jpg", "aaaaaaaa_002.jpg"]
    assert sorted(os.listdir("clips/snapshots")) == snapshots


def test_thumbnails_of_a_clip_deleted_meanwhile_are_removed(make_clip, monkeypatch):
    filename = make_clip("aaaaaaaa", seconds=3)
    monkeypatch.setattr("snapshots.update_clip_snapshots", lambda *_: False)
    generate_snapshots(filename)
    assert os.listdir("clips/snapshots") == []


def test_delete(make_clip):
    open("clips/snapshots/a.jpg", "w").close()
    delete_clip(make_clip("aaaaaaaa", snapshots=["a.jpg"]))
    assert clip_db.get_all_clips() == []
    assert os.listdir("clips") == ["snapshots"] and os.listdir("clips/snapshots") == []


def test_startup_cleanup_only_removes_temp_files(make_clip):
    make_clip("aaaaaaaa")
    for name in ("temp_1.mp4", "edit_1.mp4", "preview_1.mp4"):
        open(f"clips/{name}", "w").close()
    remove_leftover_temp_files()
    assert sorted(os.listdir("clips")) == ["aaaaaaaa.mp4", "snapshots"]
