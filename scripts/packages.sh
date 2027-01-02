#!/bin/bash
set -euo pipefail
packages=(git curl build-essential pkg-config python3-venv python3-dev python3-picamera2
    python3-numpy python3-pil python3-gpiozero jackd2 jack-example-tools libjack-jackd2-dev liblo-dev libzita-alsa-pcmi0t64
    libsndfile1-dev alsa-utils ffmpeg network-manager dnsmasq-base avahi-daemon iw
    iputils-ping bluez sudo)
python3 -c 'import RPi.GPIO' 2>/dev/null || packages+=(python3-rpi-lgpio)
command -v rpicam-hello >/dev/null || packages+=(rpicam-apps-lite)
sudo apt-get update
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-remove --no-install-recommends "${packages[@]}"
