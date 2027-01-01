from clip_db import get_sessions_from_db


def get_sessions():
    db_sessions = get_sessions_from_db()
    return [[clip["filename"] for clip in session] for session in db_sessions]


def get_session(first_filename: str):
    """Find a session by its first clip. Its position in the list can change
    between posting the list and clicking a button in it."""
    for session in get_sessions():
        if session[0] == first_filename:
            return session
    raise ValueError("this list is out of date, run /hl for a new one")
