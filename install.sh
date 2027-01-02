#!/bin/bash
# Bootstrap a clean Pi OS Lite image. Existing checkouts are never overwritten.
set -euo pipefail
if [[ $EUID == 0 ]]; then echo 'Run as the bot user.' >&2; exit 1; fi
if ! command -v git >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y git
fi
if [[ ! -e "$HOME/highlight-bot" ]]; then
    git clone --branch main https://github.com/nathanklassen7/highlight-bot.git "$HOME/highlight-bot"
fi
cd "$HOME/highlight-bot"
exec ./setup.sh
