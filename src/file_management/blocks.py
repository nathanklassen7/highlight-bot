"""Slack Block Kit pieces for the clip list."""


def _button(text: str, action_id: str, value: str, style: str | None = None) -> dict:
    button = {
        "type": "button",
        "text": {"type": "plain_text", "text": text, "emoji": True},
        "value": value,
        "action_id": action_id,
    }
    if style:
        button["style"] = style
    return button


def actions_row(elements: list[dict]) -> dict:
    return {"type": "actions", "elements": elements}


def get_collect_session_button(session_index: int):
    return _button("Collect session", "collect-session", str(session_index), "primary")


def get_preview_session_button(session_index: int):
    return _button("Preview session", "preview-session", str(session_index))


def delete_clip_button(file_name: str):
    return _button("Delete clip", "delete-clip", file_name, "danger")


def preview_clip_button(file_name: str):
    return _button("Preview", "preview-clip", file_name)


# Placeholders: the "null" action is ignored when clicked.
loading_button = _button(":loading2:", "null", "loading")
collected_button = _button("Collected! :check:", "null", "collected", "primary")

action_row = actions_row([
    _button("Collect all", "collect-all", "collect-all", "primary"),
    _button("Delete all", "delete-all", "delete-all", "danger"),
    _button("Dismiss", "dismiss", "dismiss"),
    _button("Refresh", "refresh", "refresh"),
])
