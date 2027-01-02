#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ ${1:-} != --service ]]; then
    exec systemctl --user start highlight-bot.service
fi
export PATH="$PWD/.runtime/bin:$PATH"
exec .runtime/current/bin/python -u src/main.py
