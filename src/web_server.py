import json
import mimetypes
import subprocess
import time
from pathlib import Path
from threading import Thread

from flask import Flask, send_file, send_from_directory, jsonify, request
from flask_socketio import SocketIO

from clip_db import get_all_clips, get_clip_by_filename, get_sessions_from_db
from event_bus import EventType, State
from file_management.delete_clips import delete_clip
from network_utils import get_wifi_status, connect_wifi, enable_hotspot, forget_network

# camera_config and video_utils need picamera2, so the routes that use them
# import them on demand. That keeps `python3 src/web_server.py` usable for
# frontend work on a machine without a camera.

BASE_PATH = Path(__file__).parent.parent
FRONTEND_DIST = BASE_PATH / "frontend" / "dist"

app = Flask(__name__, static_folder=None)
socketio = SocketIO(app, cors_allowed_origins="*")
CLIPS_DIR = BASE_PATH / "clips"
SNAPSHOTS_DIR = CLIPS_DIR / "snapshots"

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
            if file_path.exists():
                session_clips.append({
                    'filename': clip["filename"],
                    'path': str(file_path),
                    'size': file_path.stat().st_size,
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

    The fingerprint includes snapshot counts so background thumbnail writes
    also trigger an update without requiring a new clip row.
    """
    last_fingerprint: frozenset = frozenset()
    while True:
        current_fingerprint = frozenset(
            (c["id"], len(c["snapshots"])) for c in get_all_clips()
        )
        if current_fingerprint != last_fingerprint:
            sessions = get_sessions_with_metadata()
            socketio.emit('clips_update', json.dumps(sessions))
            last_fingerprint = current_fingerprint
        time.sleep(1)


def _camera_is_idle():
    return not _state_machine or _state_machine.state == State.IDLE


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
        'start': EventType.SLACK_START,
        'stop': EventType.SLACK_STOP,
        'clip': EventType.SLACK_CLIP,
        'poke': EventType.POKE,
    }
    event_type = actions.get(action)
    if not event_type:
        return jsonify({'error': 'Unknown action'}), 400

    _event_bus.emit(event_type)
    return jsonify({'status': 'ok'})


@app.route('/clips/file/<path:filename>')
def serve_clip(filename):
    return send_file(
        CLIPS_DIR / filename,
        mimetype=mimetypes.guess_type(filename)[0] or 'video/mp4',
        conditional=True,
    )


@app.route('/clips/snapshot/<path:filename>')
def serve_snapshot_image(filename):
    return send_file(
        SNAPSHOTS_DIR / filename,
        mimetype='image/jpeg',
        conditional=True,
    )


@app.route('/api/clips')
def api_clips():
    return jsonify(get_sessions_with_metadata())


@app.route('/api/clips/<path:filename>', methods=['DELETE'])
def api_delete_clip(filename):
    file_path = CLIPS_DIR / filename
    if not file_path.exists() and not get_clip_by_filename(filename):
        return jsonify({'error': 'File not found'}), 404
    try:
        delete_clip(filename)
        return jsonify({'status': 'ok'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/trim/<path:filename>', methods=['POST'])
def trim_video(filename):
    """Trim a video file and return the trimmed version."""
    try:
        data = request.json
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        
        if start_time is None or end_time is None or start_time >= end_time:
            return jsonify({'error': 'invalid start or end time'}), 400

        # Generate unique filename for trimmed video
        trimmed_filename = f"temp_{filename}"
        input_path = CLIPS_DIR / filename
        output_path = CLIPS_DIR / trimmed_filename

        # Use ffmpeg to trim the video
        duration = end_time - start_time
        command = [
            'ffmpeg', '-y',
            '-i', str(input_path),
            '-ss', str(start_time),
            '-t', str(duration),
            '-c', 'copy',  # Copy streams without re-encoding
            str(output_path)
        ]
        
        subprocess.run(command, check=True, capture_output=True)

        # Delete original file and rename trimmed file to original name
        input_path.unlink()  # Delete the original file
        output_path.rename(input_path)  # Rename trimmed file to original name
        
        return jsonify({
            'download_url': f'/clips/file/{filename}'
        })
        
    except Exception as e:
        print(f"Error trimming video: {e}")
        return jsonify({'error': str(e)}), 500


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
    if not _camera_is_idle():
        return jsonify({'error': 'Stop recording before changing preset.'}), 400

    data = request.json
    name = data.get('preset', '')
    try:
        apply_preset(name)
        return jsonify({'status': 'ok'})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@app.route('/api/config', methods=['POST'])
def api_config_update():
    from camera_config import update_field, EDITABLE_FIELDS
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
    except (ValueError, TypeError) as e:
        return jsonify({'error': str(e)}), 400


@app.route('/api/config/timeout', methods=['POST'])
def api_config_timeout():
    data = request.json
    try:
        hours = float(data.get('value', ''))
        if hours <= 0:
            return jsonify({'error': 'Timeout must be positive.'}), 400
        if _state_machine:
            _state_machine.inactivity_timeout = hours * 3600
            _state_machine.save_timeout()
        return jsonify({'status': 'ok'})
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid value.'}), 400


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


@app.route('/api/wifi/status')
def wifi_status():
    try:
        return jsonify(get_wifi_status())
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/wifi/connect', methods=['POST'])
def wifi_connect():
    data = request.json
    ssid = data.get('ssid', '').strip()
    password = data.get('password', '').strip()

    if not ssid:
        return jsonify({'error': 'SSID is required'}), 400

    Thread(target=connect_wifi, args=(ssid, password), daemon=True).start()
    return jsonify({'status': 'connecting'})


@app.route('/api/wifi/hotspot', methods=['POST'])
def wifi_hotspot():
    try:
        enable_hotspot()
        return jsonify({'status': 'ok'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/wifi/forget', methods=['POST'])
def wifi_forget():
    data = request.json
    ssid = data.get('ssid', '').strip()
    if not ssid or ssid == 'Hotspot':
        return jsonify({'error': 'Invalid network'}), 400
    try:
        forget_network(ssid)
        return jsonify({'status': 'ok'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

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