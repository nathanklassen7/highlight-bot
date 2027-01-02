#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ ${1:-} == --hotspot ]]; then
    # Both the test and recovery must survive the SSH session disappearing.
    uuid=$(nmcli -g GENERAL.CON-UUID device show wlan0)
    [[ $uuid =~ ^[0-9a-f-]{36}$ ]] || { echo 'Connect wlan0 to saved WiFi first.'; exit 1; }
    [[ $(nmcli -g 802-11-wireless.mode con show uuid "$uuid") == infrastructure ]]
    curl -fsS --max-time 3 localhost:8080/api/bot/status | grep -q IDLE
    echo '[["check"],null]' | sudo -n /usr/local/libexec/highlight-bot-wifi >/dev/null
    systemd-run --user --collect --unit=highlight-bot-recover --on-active=65s \
        --timer-property=AccuracySec=1s "$PWD/scripts/recover.sh" "$uuid"
    systemctl --user is-active --quiet highlight-bot-recover.timer
    echo 'Switching to the configured hotspot for one minute. Reconnect over SSH afterward.'
    exec curl -fsS --max-time 5 -X POST localhost:8080/api/wifi/hotspot
fi
errors=0
check() {
    local name=$1
    shift
    if "$@" >/dev/null 2>&1; then
        echo "PASS  $name"
    else
        echo "FAIL  $name"
        errors=$((errors+1))
    fi
}
check 'Camera detected' bash -c 'rpicam-hello --list-cameras 2>&1 | grep -Eq "^[0-9]+ :"'
check 'Audio capture card (arecord -l)' bash -c 'arecord -l | grep -q "^card "'
check 'JACK capture port' bash -c 'jack_lsp -s default | grep -q ^system:capture_1'
check 'jack_capture OSC support' bash -c 'ldd .runtime/bin/jack_capture | grep -q liblo.so'
check 'GPIO libraries and permissions' .runtime/current/bin/python -c 'import RPi.GPIO, gpiozero, os; assert os.access("/dev/gpiochip0", os.R_OK|os.W_OK)'
if timeout 5 bluetoothctl list 2>/dev/null | grep -q Controller; then
    echo 'PASS  Bluetooth controller'
else
    echo 'NOTE  Bluetooth unavailable (optional shutter)'
fi
check 'NetworkManager' systemctl is-active NetworkManager
check 'WiFi country' bash -c '/usr/sbin/iw reg get | grep -Eq "^country [A-Z]{2}:"'
check '5 GHz AP mode and channel 36' bash -c '/usr/sbin/iw list | grep -Eq "[*] AP$" && /usr/sbin/iw list | grep -E "5180(\.0)? MHz " | grep -Ev "disabled|no IR|radar"'
check 'WiFi permissions and enabled radio' bash -c 'echo "$1" | sudo -n /usr/local/libexec/highlight-bot-wifi | grep -qx enabled' _ '[["check"],null]'
check 'Local hostname service' systemctl is-active avahi-daemon
check 'Hotspot configuration' bash -c 'curl -fsS --max-time 3 localhost:8080/api/wifi/status |
    .runtime/current/bin/python -c "$1"' _ 'import json,sys
sys.path.insert(0,"src")
from wifi_helper import check_credentials
ap=json.load(sys.stdin)["hotspot"]
assert ap["password"]
check_credentials(ap["ssid"],ap["password"])'
check 'Automatic startup' systemctl --user is-enabled highlight-bot.service
check 'User services at boot' bash -c 'loginctl show-user "$USER" -p Linger | grep -q =yes'
check 'Running bot API' bash -c 'curl -fsS --max-time 3 localhost:8080/api/bot/status | grep -Eq "IDLE|RECORDING|SAVING"'
check 'At least 1 GiB free' test "$(df -Pk . | awk 'END {print $4}')" -gt 1048576
df -h . | awk 'END {print "Free space: " $4}'
echo "http://$(hostname).local:8080"
if ((errors)); then
    echo "$errors checks failed. See journalctl -b --user-unit=highlight-bot --user-unit=highlight-bot-audio"
    exit 1
fi
