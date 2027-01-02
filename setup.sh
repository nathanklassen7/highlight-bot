#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $EUID == 0 || $PWD != "$HOME/highlight-bot" ]]; then
    echo 'Run ./setup.sh from ~/highlight-bot as the bot user, without sudo.' >&2
    exit 1
fi
mkdir -p .runtime
exec 9>.runtime/setup.lock
flock -n 9 || { echo 'Another setup or update is running.'; exit 1; }
if systemctl --user is-active --quiet highlight-bot; then
    curl -fsS --max-time 3 localhost:8080/api/bot/status | grep -q IDLE ||
        { echo 'Stop recording and check the web service before running setup.'; exit 1; }
fi
sudo -v
scripts/packages.sh
scripts/build-audio.sh
venv=$(scripts/environment.sh)
for device in audio camera; do
    file="${device}_config.json"
    if [[ ! -e $file ]]; then cp "default_$file" "$file"; fi
    python3 -m json.tool "$file" >/dev/null
done
# Keep sudo restricted to a root-owned, isolated helper with no command arguments.
user=$(id -un)
[[ $user =~ ^[a-z_][a-z0-9_-]*$ ]]
helper=/usr/local/libexec/highlight-bot-wifi
rule=$(mktemp)
trap 'rm -f "$rule"' EXIT
printf '%s ALL=(root) NOPASSWD: %s ""\n' "$user" "$helper" > "$rule"
sudo visudo -cf "$rule"
sudo install -D -o root -g root -m 755 src/wifi_helper.py "$helper"
sudo install -o root -g root -m 440 "$rule" "/etc/sudoers.d/highlight-bot-$user"
echo '[["check"],null]' | sudo -n "$helper"
sudo loginctl enable-linger "$user"
sudo systemctl enable --now avahi-daemon
# Run the old ExecStop before replacing a legacy tmux unit.
if systemctl --user is-active --quiet highlight-bot; then
    curl -fsS --max-time 3 localhost:8080/api/bot/status | grep -q IDLE
    systemctl --user stop highlight-bot
fi
ln -sfn "../$venv" .runtime/current
units="$HOME/.config/systemd/user"
mkdir -p "$units"
for file in systemd/highlight-bot*; do
    target="$units/${file##*/}"
    if [[ -f $target && ! -L $target && ! -e $target.pre-setup ]]; then cp "$target" "$target.pre-setup"; fi
    ln -sfn "$PWD/$file" "$target"
done
systemctl --user daemon-reload
systemctl --user enable --now highlight-bot.service highlight-bot-update.timer
for i in {1..30}; do
    if curl -fs --max-time 2 localhost:8080/api/bot/status >/dev/null; then break; fi
    sleep 1
done
./doctor.sh
