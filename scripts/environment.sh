#!/bin/bash
# Print the path only after the environment can be used. Keep old versions for rollback.
set -euo pipefail
source_dir=${1:-.}
key=$( { python3 -V; cat "$source_dir/requirements.txt"; } | sha256sum | cut -d' ' -f1)
dir=".runtime/venv-$key"
if [[ ! -e "$dir/.ready" ]]; then
    python3 -m venv --system-site-packages "$dir" >&2
    "$dir/bin/python" -m pip install --disable-pip-version-check -r "$source_dir/requirements.txt" >&2
fi
"$dir/bin/python" -c 'import RPi.GPIO, gpiozero, picamera2, PIL, numpy, evdev, pythonosc, flask_socketio'
"$dir/bin/python" -m compileall -q "$source_dir/src" >&2
test -s "$source_dir/frontend/dist/index.html"
touch "$dir/.ready"
echo "$dir"
