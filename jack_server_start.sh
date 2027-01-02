#!/bin/bash
set -eu
card=$(python3 scripts/audio-device.py)
echo "Recording from ALSA card $card"
export JACK_NO_AUDIO_RESERVATION=1
flags=(-R)
if (( $(ulimit -r) < 10 )); then
    echo 'Real-time scheduling unavailable. Running JACK at normal priority.'
    flags=(-r)
fi
exec jackd "${flags[@]}" -dalsa -C "hw:$card,0" -r48000 -p1024 -n3
