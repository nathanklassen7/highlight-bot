import json
import subprocess
import time
import uuid
from pathlib import Path
from threading import Thread

from flask import Flask, Response, send_file, send_from_directory, jsonify, request
from flask_socketio import SocketIO
from werkzeug.exceptions import InternalServerError

from clip_db import get_all_clips, get_clip_by_filename, get_clips, get_sessions_from_db, update_clip_duration
from clip_zip import close_clips, open_clips, stream_zip, zip_size
from event_bus import EventType, State
from ffmpeg_utils import get_duration, remove_temp_file, run_ffmpeg
from file_management.delete_clips import clip_files_lock, delete_clip, delete_clips
from network_utils import WifiBusy, wifi
from snapshots import generate_snapshots

# camera_config and video_utils need picamera2, so the routes that use them
# import them on demand. That keeps `python3 src/web_server.py` usable for
# frontend work on a machine without a camera.

BASE_PATH = Path(__file__).parent.parent
FRONTEND_DIST = BASE_PATH / "frontend" / "dist"

app = Flask(__name__, static_folder=None)
socketio = SocketIO(app, cors_allowed_origins="*")
CLIPS_DIR = BASE_PATH / "clips"
SNAPSHOTS_DIR = CLIPS_DIR / "snapshots"

# A paused or vanished download keeps its clips open, so their space on the SD
# card isn't freed when they are deleted. Give up after this long.
ZIP_STALL_TIMEOUT_S = 120

_event_bus = None
_state_machine = None

def get_sessions_with_metadata():
    """Get sessions with metadata for each clip from the database."""
    db_sessions = get_sessions_from_db()
    sessions_with_metadata = []

    for session in db_sessions:
        session_clips = []
        for clip in session:
            file_path = CLIPS_DIR / clip["filename"]
            try:
                size = file_path.stat().st_size
            except FileNotFoundError:
                continue
            session_clips.append({
                'id': clip["id"],
                'filename': clip["filename"],
                'path': str(file_path),
                'size': size,
                'created_at': clip["created_at"].isoformat(),
                'resolution_preset': clip.get("resolution_preset"),
                'duration': clip.get("duration"),
                'snapshots': clip.get("snapshots", []),
            })
        if session_clips:
            sessions_with_metadata.append(session_clips)

    return sessions_with_metadata

def monitor_clips():
    """Monitor the DB for clip changes and emit updates.

    The fingerprint includes snapshot counts and durations so background
    thumbnail writes and trims also trigger an update.
    """
    last_fingerprint: frozenset = frozenset()
    while True:
        try:
            current_fingerprint = frozenset(
                (c["id"], len(c["snapshots"]), c["duration"]) for c in get_all_clips()
            )
            if current_fingerprint != last_fingerprint:
                sessions = get_sessions_with_metadata()
                socketio.emit('clips_update', json.dumps(sessions))
                last_fingerprint = current_fingerprint
        except Exception as e:
            print(f"Error checking for clip changes: {e}")
        time.sleep(1)


@app.errorhandler(InternalServerError)
def handle_unexpected_error(e):
    """The frontend always parses JSON, so don't answer with Flask's HTML page."""
    return jsonify({'error': str(e.original_exception or e)}), 500


def _camera_is_idle():
    return not _state_machine or _state_machine.state == State.IDLE


def installed_version():
    try:
        return subprocess.check_output(
            ['git', 'rev-parse', '--short', 'HEAD'], cwd=BASE_PATH,
            text=True, timeout=3, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return 'unknown'


VERSION = installed_version()


@app.route('/api/bot/version')
def bot_version():
    try:
        status = (BASE_PATH / '.runtime' / 'status').read_text().strip()
    except OSError:
        status = 'No update check yet'
    return jsonify({'commit': VERSION, 'status': status})


@app.route('/api/bot/status')
def bot_status():
    if not _state_machine:
        return jsonify({'state': 'unknown'})
    return jsonify({'state': _state_machine.state.name})


@app.route('/api/bot/action', methods=['POST'])
def bot_action():
    if not _event_bus:
        return jsonify({'error': 'Bot not initialized'}), 500

    action = request.json.get('action')
    actions = {
        'start': EventType.WEB_START,
        'stop': EventType.WEB_STOP,
        'clip': EventType.WEB_CLIP,
        'poke': EventType.POKE,
    }
    event_type = actions.get(action)
    if not event_type:
        return jsonify({'error': 'Unknown action'}), 400

    _event_bus.emit(event_type)
    return jsonify({'status': 'ok'})


# Clip names never contain a slash. <filename> refuses one, where
# <path:filename> would let "../.env" out of the clips folder.
@app.route('/clips/file/<filename>')
def serve_clip(filename):
    return send_from_directory(CLIPS_DIR, filename)


@app.route('/clips/snapshot/<filename>')
def serve_snapshot_image(filename):
    return send_from_directory(SNAPSHOTS_DIR, filename)


@app.route('/api/clips')
def api_clips():
    return jsonify(get_sessions_with_metadata())


@app.route('/api/clips/<filename>', methods=['DELETE'])
def api_delete_clip(filename):
    file_path = CLIPS_DIR / filename
    if not file_path.exists() and not get_clip_by_filename(filename):
        return jsonify({'error': 'File not found'}), 404
    try:
        delete_clip(filename)
        return jsonify({'status': 'ok'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# These two take clip ids and never a path. The file names come from the database.
@app.route('/api/clips/delete', methods=['POST'])
def api_delete_clips():
    data = request.get_json(silent=True)
    ids = data.get('ids') if isinstance(data, dict) else None
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
        return jsonify({'error': 'ids must be a list of clip ids'}), 400
    return jsonify(delete_clips(ids))


@app.route('/api/clips/zip')
def api_zip_clips():
    files = open_clips(get_clips(request.args.get('ids', '').split(',')), CLIPS_DIR)
    if not files:
        return jsonify({'error': 'These clips no longer exist'}), 404

    connection = request.environ.get('werkzeug.socket')
    if connection:
        connection.settimeout(ZIP_STALL_TIMEOUT_S)

    started = files[0][0].filename.removesuffix('.mp4')
    count = f"{len(files)}-clip{'s' if len(files) != 1 else ''}"
    response = Response(stream_zip(files), mimetype='application/zip')
    response.call_on_close(lambda: close_clips(files))
    response.content_length = zip_size(files)
    response.headers.set('Content-Disposition', 'attachment', filename=f'highlights_{started}_{count}.zip')
    return response


@app.route('/trim/<filename>', methods=['POST'])
def trim_video(filename):
    """Trim a clip in place."""
    if not get_clip_by_filename(filename):
        return jsonify({'error': 'File not found'}), 404
    data = request.json
    start_time = data.get('start_time')
    end_time = data.get('end_time')
    if start_time is None or end_time is None or start_time >= end_time:
        return jsonify({'error': 'invalid start or end time'}), 400

    input_path = CLIPS_DIR / filename
    output_path = CLIPS_DIR / f"temp_{uuid.uuid4().hex}.mp4"
    run_ffmpeg([
        '-i', str(input_path),
        '-ss', str(start_time),
        '-t', str(end_time - start_time),
        '-c', 'copy',  # Copy streams without re-encoding
        str(output_path),
    ])
    with clip_files_lock:
        if not get_clip_by_filename(filename):
            remove_temp_file(str(output_path))
            return jsonify({'error': 'This clip was deleted while it was being trimmed'}), 404
        output_path.replace(input_path)

    update_clip_duration(filename, get_duration(str(input_path)))
    Thread(target=generate_snapshots, args=(filename,), daemon=True).start()
    return jsonify({'download_url': f'/clips/file/{filename}'})


@app.route('/api/snapshot', methods=['POST'])
def api_snapshot():
    from video_utils import capture_frame
    try:
        capture_frame()
        return jsonify({'status': 'ok', 'ts': time.time()})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/snapshot')
def serve_snapshot():
    snapshot = BASE_PATH / 'snapshot.jpg'
    if not snapshot.exists():
        return 'No snapshot', 404
    return send_file(snapshot, mimetype='image/jpeg')


@app.route('/api/config')
def api_config_get():
    from camera_config import read_config, EDITABLE_FIELDS, get_field_value, PRESETS, get_current_preset
    cfg = read_config()
    fields = []
    for key, field in EDITABLE_FIELDS.items():
        fields.append({
            'key': key,
            'label': field['label'],
            'type': field['type'],
            'value': get_field_value(cfg, key),
        })
    timeout_hours = _state_machine.inactivity_timeout / 3600 if _state_machine else None
    return jsonify({
        'fields': fields,
        'presets': list(PRESETS.keys()),
        'current_preset': get_current_preset(cfg),
        'timeout_hours': timeout_hours,
    })


@app.route('/api/config/preset', methods=['POST'])
def api_config_preset():
    from camera_config import apply_preset
    from video_utils import CameraBusyError
    if not _camera_is_idle():
        return jsonify({'error': 'Stop recording before changing preset.'}), 400

    data = request.json
    name = data.get('preset', '')
    try:
        apply_preset(name)
        return jsonify({'status': 'ok'})
    except (ValueError, CameraBusyError) as e:
        return jsonify({'error': str(e)}), 400


@app.route('/api/config', methods=['POST'])
def api_config_update():
    from camera_config import update_field, EDITABLE_FIELDS
    from video_utils import CameraBusyError
    if not _camera_is_idle():
        return jsonify({'error': 'Stop recording before editing config.'}), 400

    data = request.json
    key = data.get('key', '')
    value = data.get('value', '')

    if key not in EDITABLE_FIELDS:
        return jsonify({'error': f'Unknown config key: {key}'}), 400

    try:
        update_field(key, str(value))
        return jsonify({'status': 'ok'})
    except (ValueError, CameraBusyError) as e:
        return jsonify({'error': str(e)}), 400


@app.route('/api/config/timeout', methods=['POST'])
def api_config_timeout():
    data = request.json
    try:
        hours = float(data.get('value', ''))
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid value.'}), 400
    try:
        if _state_machine:
            _state_machine.set_inactivity_timeout(hours)
        return jsonify({'status': 'ok'})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@app.route('/api/config/reset', methods=['POST'])
def api_config_reset():
    from camera_config import reset_config
    if not _camera_is_idle():
        return jsonify({'error': 'Stop recording before resetting config.'}), 400

    reset_config()
    return jsonify({'status': 'ok'})


@app.route('/api/temperature')
def api_temperature():
    try:
        result = subprocess.run(
            ['vcgencmd', 'measure_temp'],
            capture_output=True, text=True, timeout=5
        )
        temp = result.stdout.strip().replace("temp=", "").replace("'C", "")
        return jsonify({'temp': float(temp)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.errorhandler(WifiBusy)
def wifi_busy(error):
    return jsonify({'error': str(error)}), 409


@app.route('/api/wifi/status')
def wifi_status():
    return jsonify(wifi.status())


@app.route('/api/wifi/networks')
def wifi_networks():
    return jsonify(wifi.networks())


@app.route('/api/wifi/connect', methods=['POST'])
def wifi_connect():
    data = request.json
    try:
        join_id = wifi.join(
            data.get('ssid', ''), data.get('password', ''), bool(data.get('hidden')))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    return jsonify({'id': join_id})


@app.route('/api/wifi/scan', methods=['POST'])
def wifi_scan():
    wifi.request_scan()
    return jsonify({'status': 'ok'})


@app.route('/api/wifi/hotspot', methods=['POST'])
def wifi_hotspot():
    wifi.request_hotspot()
    return jsonify({'status': 'ok'})


@app.route('/api/wifi/forget', methods=['POST'])
def wifi_forget():
    wifi.forget(request.json.get('ssid', ''))
    return jsonify({'status': 'ok'})


@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_react(path):
    """Serve the React SPA. Static assets are served directly; all other
    paths return index.html so React Router can handle them."""
    if path and (FRONTEND_DIST / path).is_file():
        return send_from_directory(str(FRONTEND_DIST), path)
    return send_from_directory(str(FRONTEND_DIST), 'index.html')


def init_web_server(event_bus=None, state_machine=None):
    global _event_bus, _state_machine
    _event_bus = event_bus
    _state_machine = state_machine

    monitor_thread = Thread(target=monitor_clips, daemon=True)
    monitor_thread.start()

    socketio.run(app, host='0.0.0.0', port=8080, allow_unsafe_werkzeug=True)

if __name__ == "__main__":
    init_web_server() 