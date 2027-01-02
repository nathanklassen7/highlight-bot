#!/bin/bash
# Only called by the opt-in timed hotspot test.
set -eu
cd "$(dirname "$0")/.."
exec .runtime/current/bin/python - "$1" <<'PY'
import sys
import time
sys.path.insert(0, 'src')
from network_utils import wifi, WifiError
for attempt in range(3):
    try:
        wifi._activate('previous network', sys.argv[1])
        break
    except WifiError as error:
        print(error, flush=True)
        time.sleep(3)
else:
    sys.exit('Could not restore the previous network')
PY
