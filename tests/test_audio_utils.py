from unittest.mock import Mock

import audio_utils


def test_capture_ignores_console_eof_under_systemd(monkeypatch):
    launch = Mock()
    monkeypatch.setattr(audio_utils, 'Popen', launch)
    monkeypatch.setattr(audio_utils, '_capture', None)
    audio_utils.start_recording_audio()
    args = launch.call_args.args[0]
    assert '--no-stdin' in args
    assert args[args.index('-O') + 1] == str(audio_utils.PORT)
