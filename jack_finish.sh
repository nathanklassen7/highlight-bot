#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname -- "$0")" && pwd)"
# Rename into place: the app reads the file as soon as it exists.
date +%s.%N > "${SCRIPT_DIR}/time.tme.tmp" && mv "${SCRIPT_DIR}/time.tme.tmp" "${SCRIPT_DIR}/time.tme"
