"""Deleting several clips at once, and downloading them as one zip file."""

import io
import os
import zipfile
from datetime import datetime

import pytest

import clip_db
import web_server
from file_management import delete_clips


@pytest.fixture
def client():
    return web_server.app.test_client()


def ids_left():
    return [clip["id"] for clip in clip_db.get_all_clips()]


def open_zip(response):
    assert response.status_code == 200
    assert response.content_length == len(response.data)
    archive = zipfile.ZipFile(io.BytesIO(response.data))
    assert archive.testzip() is None
    return archive


def test_deletes_only_the_given_clips(client, make_clip):
    for clip_id in ("aaaaaaaa", "bbbbbbbb", "cccccccc"):
        make_clip(clip_id)
    response = client.post("/api/clips/delete", json={"ids": ["aaaaaaaa", "cccccccc", "already-gone"]})
    assert response.json == {"deleted": ["aaaaaaaa", "cccccccc"], "failed": []}
    assert ids_left() == ["bbbbbbbb"]
    assert sorted(os.listdir("clips")) == ["bbbbbbbb.mp4", "snapshots"]


def test_keeps_a_clip_saved_during_the_delete(client, make_clip, monkeypatch):
    make_clip("aaaaaaaa")
    make_clip("bbbbbbbb")
    delete_clip = delete_clips.delete_clip

    def save_another_then_delete(filename):
        if "cccccccc" not in ids_left():
            make_clip("cccccccc")
        delete_clip(filename)

    monkeypatch.setattr(delete_clips, "delete_clip", save_another_then_delete)
    client.post("/api/clips/delete", json={"ids": ["aaaaaaaa", "bbbbbbbb"]})
    assert ids_left() == ["cccccccc"]


def test_a_clip_that_cannot_be_deleted_is_reported_and_stays_complete(client, make_clip, monkeypatch):
    open("clips/snapshots/b.jpg", "w").close()
    for clip_id in ("aaaaaaaa", "bbbbbbbb", "cccccccc"):
        make_clip(clip_id, snapshots=["b.jpg"] if clip_id == "bbbbbbbb" else None)
    remove = os.remove

    def refuse_one(path):
        if "bbbbbbbb" in str(path):
            raise PermissionError("not allowed")
        remove(path)

    monkeypatch.setattr(os, "remove", refuse_one)
    response = client.post("/api/clips/delete", json={"ids": ["aaaaaaaa", "bbbbbbbb", "cccccccc"]})
    assert response.json == {
        "deleted": ["aaaaaaaa", "cccccccc"],
        "failed": [{"id": "bbbbbbbb", "error": "not allowed"}],
    }
    (session,) = client.get("/api/clips").json
    assert [clip["id"] for clip in session] == ["bbbbbbbb"]
    assert os.listdir("clips/snapshots") == ["b.jpg"]


@pytest.mark.parametrize("body", [{}, [], {"ids": []}, {"ids": "aaaaaaaa"}, {"ids": [1]}, {"ids": [["aaaaaaaa"]]}])
def test_refuses_a_delete_without_a_list_of_ids(client, make_clip, body):
    make_clip("aaaaaaaa")
    assert client.post("/api/clips/delete", json=body).status_code == 400
    assert ids_left() == ["aaaaaaaa"]


@pytest.mark.parametrize("path", ["../.env", "..%2F.env", "clips/../.env", "aaaaaaaa.mp4"])
def test_ids_are_not_paths(client, make_clip, app_dir, path):
    env = app_dir / ".env"
    env.write_text("TOKEN=secret")
    make_clip("aaaaaaaa")
    assert client.get(f"/api/clips/zip?ids={path}").status_code == 404
    assert client.post("/api/clips/delete", json={"ids": [path]}).json == {"deleted": [], "failed": []}
    assert env.exists() and ids_left() == ["aaaaaaaa"]


def test_deleting_during_a_trim_does_not_bring_the_clip_back(client, make_clip, monkeypatch):
    filename = make_clip("aaaaaaaa", seconds=2)
    run_ffmpeg = web_server.run_ffmpeg

    def trim_while_deleting(args):
        run_ffmpeg(args)
        client.post("/api/clips/delete", json={"ids": ["aaaaaaaa"]})

    monkeypatch.setattr(web_server, "run_ffmpeg", trim_while_deleting)
    response = client.post(f"/trim/{filename}", json={"start_time": 0, "end_time": 1})
    assert response.status_code == 404 and "deleted" in response.json["error"]
    assert os.listdir("clips") == ["snapshots"]


def test_zip_holds_the_given_clips_under_readable_names(client, make_clip):
    make_clip("bbbbbbbb", created_at=datetime(2026, 12, 31, 18, 6, 2))
    make_clip("aaaaaaaa", created_at=datetime(2026, 12, 31, 18, 5, 9))
    make_clip("cccccccc", created_at=datetime(2026, 12, 31, 18, 7))
    response = client.get("/api/clips/zip?ids=bbbbbbbb,aaaaaaaa")
    assert response.headers["Content-Disposition"] == (
        "attachment; filename=highlights_2026-12-31_18-05-09_2-clips.zip")
    archive = open_zip(response)
    assert archive.namelist() == ["2026-12-31_18-05-09.mp4", "2026-12-31_18-06-02.mp4"]
    assert archive.read("2026-12-31_18-05-09.mp4") == b"video"
    assert {info.compress_type for info in archive.infolist()} == {zipfile.ZIP_STORED}


def test_zip_with_the_clock_set_back(client, make_clip):
    for clip_id in ("aaaaaaaa", "bbbbbbbb"):
        make_clip(clip_id, created_at=datetime(1970, 1, 1))
    archive = open_zip(client.get("/api/clips/zip?ids=aaaaaaaa,bbbbbbbb"))
    assert archive.namelist() == ["1970-01-01_00-00-00.mp4", "1970-01-01_00-00-00_2.mp4"]


def test_zip_stays_complete_when_a_clip_is_deleted_or_trimmed_midway(client, make_clip, app_dir):
    for clip_id in ("aaaaaaaa", "bbbbbbbb", "cccccccc"):
        make_clip(clip_id)
    response = client.get("/api/clips/zip?ids=aaaaaaaa,bbbbbbbb,cccccccc", buffered=False)
    client.post("/api/clips/delete", json={"ids": ["bbbbbbbb"]})
    (app_dir / "trimmed").write_bytes(b"vid")
    (app_dir / "trimmed").replace(app_dir / "clips/cccccccc.mp4")
    archive = open_zip(response)
    assert [archive.read(name) for name in archive.namelist()] == [b"video"] * 3


def test_zip_leaves_out_clips_that_are_already_gone(client, make_clip, app_dir):
    make_clip("aaaaaaaa")
    (app_dir / "clips" / make_clip("bbbbbbbb")).unlink()
    response = client.get("/api/clips/zip?ids=aaaaaaaa,bbbbbbbb,cccccccc")
    assert len(open_zip(response).namelist()) == 1
    assert "_1-clip.zip" in response.headers["Content-Disposition"]


def test_zip_size_is_right_past_4_gb(client, make_clip, monkeypatch):
    monkeypatch.setattr(zipfile, "ZIP64_LIMIT", 200)  # where zipfile switches format
    ids = [f"{i:08d}" for i in range(5)]
    for clip_id in ids:
        make_clip(clip_id)
    assert len(open_zip(client.get(f"/api/clips/zip?ids={','.join(ids)}")).namelist()) == 5
