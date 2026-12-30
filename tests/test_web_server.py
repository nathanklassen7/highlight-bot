import time

import pytest

import clip_db
import web_server


@pytest.fixture
def client():
    return web_server.app.test_client()


def test_serves_and_deletes_clips(client, make_clip):
    filename = make_clip("aaaaaaaa")
    assert client.get(f"/clips/file/{filename}").data == b"video"
    assert client.delete(f"/api/clips/{filename}").json == {"status": "ok"}
    assert client.get(f"/clips/file/{filename}").status_code == 404


@pytest.mark.parametrize("path", ["../.env", "..%2F.env", "snapshots/../../.env"])
def test_does_not_reach_outside_the_clips_folder(client, app_dir, path):
    env = app_dir / ".env"
    env.write_text("SLACK_BOT_TOKEN=secret")
    for route in ("/clips/file/", "/clips/snapshot/"):
        assert b"secret" not in client.get(route + path).data
    client.delete(f"/api/clips/{path}")
    client.post(f"/trim/{path}", json={"start_time": 0, "end_time": 1})
    assert env.exists()


def test_trim_updates_duration_and_thumbnails(client, make_clip):
    filename = make_clip("aaaaaaaa", seconds=5)
    response = client.post(f"/trim/{filename}", json={"start_time": 0, "end_time": 1})
    assert response.status_code == 200
    assert clip_db.get_clip_by_filename(filename)["duration"] == pytest.approx(1, abs=0.3)
    deadline = time.monotonic() + 5
    while clip_db.get_clip_by_filename(filename)["snapshots"] != ["aaaaaaaa_001.jpg"]:
        assert time.monotonic() < deadline
        time.sleep(0.05)


def test_failed_trim_keeps_the_clip_and_answers_with_json(client, make_clip, app_dir):
    filename = make_clip("aaaaaaaa")  # not a real video
    response = client.post(f"/trim/{filename}", json={"start_time": 0, "end_time": 1})
    assert response.status_code == 500 and "error" in response.json
    assert (app_dir / "clips" / filename).read_bytes() == b"video"
    assert not list((app_dir / "clips").glob("temp_*"))


def test_trim_unknown_clip(client):
    assert client.post("/trim/nope.mp4", json={"start_time": 0, "end_time": 1}).status_code == 404


def test_clip_list_skips_missing_files(client, make_clip, app_dir):
    make_clip("aaaaaaaa")
    (app_dir / "clips" / make_clip("bbbbbbbb")).unlink()
    (session,) = web_server.get_sessions_with_metadata()
    assert [clip["filename"] for clip in session] == ["aaaaaaaa.mp4"]


def test_bad_config_value_gets_an_explanation(client, camera):
    response = client.post("/api/config", json={"key": "buffer_duration", "value": "-5"})
    assert response.status_code == 400
    assert "between 1 and 120" in response.json["error"]
