from datetime import datetime, timedelta

import pytest

from file_management.get_blocks_from_files import MAX_BLOCKS, get_blocks_from_files
from file_management.get_sessions import get_session
from upload_with_slack import upload_videos_sequentially
import clip_db

START = datetime(2026, 1, 1, 12, 0)


def titles(blocks):
    return [b["text"]["text"] for b in blocks if b["type"] == "section" and b["text"]["type"] == "plain_text"]


@pytest.mark.parametrize("count", [1, 23, 24, 60])
def test_list_fits_in_one_slack_message(make_clip, count):
    for i in range(count):
        make_clip(f"{i:08x}", created_at=START + timedelta(minutes=i))
    blocks = get_blocks_from_files()
    assert len(blocks) <= MAX_BLOCKS
    assert blocks[-1]["elements"][0]["action_id"] == "collect-all"
    hidden = count - len(titles(blocks))
    if hidden:
        assert f"{hidden} newer clips not shown" in blocks[-2]["text"]["text"]


def test_session_buttons_keep_pointing_at_their_session(make_clip):
    first = make_clip("aaaaaaaa", created_at=START)
    second = make_clip("bbbbbbbb", created_at=START + timedelta(hours=1))
    buttons = [b["elements"][0]["value"] for b in get_blocks_from_files()
               if b["type"] == "actions" and b["elements"][0]["action_id"] == "collect-session"]
    assert buttons == [first, second]

    clip_db.delete_clip_record(first)
    assert get_session(buttons[1]) == [second]
    with pytest.raises(ValueError, match="out of date"):
        get_session(buttons[0])


def test_collect_continues_past_a_missing_file(make_clip, app_dir):
    missing, present = make_clip("aaaaaaaa"), make_clip("bbbbbbbb")
    (app_dir / "clips" / missing).unlink()
    uploaded = []
    upload_videos_sequentially(lambda name, path: uploaded.append(name), [missing, present])
    assert uploaded == [present]
    assert clip_db.get_all_clips() == []
