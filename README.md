This code runs on a Raspberry Pi in the Faire office. It records video into a circular buffer, and when the Clip button is pressed it saves the **past** 20 seconds of footage.

To push updates, simply merge code to main and the Raspberry Pi will pull it when it is next rebooted.

## Setup on a new Raspberry Pi

### Prerequisites

- Raspberry Pi 4 (2GB+ RAM recommended)
- Raspberry Pi OS (headless / Lite recommended)
- Camera module connected via CSI
- USB audio interface
- SSH access

### 1. Install system dependencies

```bash
sudo apt update && sudo apt install -y \
    python3-pip python3-venv python3-dev \
    python3-picamera2 python3-numpy python3-gpiozero \
    jackd2 libjack-jackd2-dev liblo-dev libsndfile1-dev \
    tmux ffmpeg libcamera-apps git \
    network-manager dnsmasq-base avahi-daemon iw
```

### 2. Build jack_capture from source

The apt version of `jack_capture` is compiled without OSC support. Build from source with `liblo`:

```bash
git clone https://github.com/kmatheussen/jack_capture.git /tmp/jack_capture
cd /tmp/jack_capture
make
sudo make install
```

### 3. Clone and install

```bash
git clone <repo-url> ~/highlight-bot
cd ~/highlight-bot
python3 -m venv --system-site-packages env
source env/bin/activate
pip install -r requirements.txt
```

### 4. Change settings (optional)

The defaults work without any settings. To change one, create a `.env` file in the project root:

```bash
# BT_SHUTTER_DEVICE_NAME="AB Shutter3"  # Part of the Bluetooth shutter's name
# SOUND_CARD_INDEX=3                    # Sound card that JACK records from
```

### 5. Set up audio

Pin the USB audio device to a stable card index at 3 so it doesn't shift between boots:

```bash
echo 'options snd_usb_audio index=3' | sudo tee /etc/modprobe.d/alsa-base.conf
```

Both `camera_config.json` and `audio_config.json` are created automatically from their defaults on first run. To customize them beforehand:

```bash
cp default_camera_config.json camera_config.json
cp default_audio_config.json audio_config.json
```

### 6. Set up auto-start

Install the systemd user service:

```bash
mkdir -p ~/.config/systemd/user

cat > ~/.config/systemd/user/highlight-bot.service << 'EOF'
[Unit]
Description=Highlight Bot
After=network-online.target sound.target
Wants=network-online.target

[Service]
Type=forking
ExecStart=%h/highlight-bot/start.sh
ExecStop=%h/highlight-bot/stop.sh
RemainAfterExit=yes
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
EOF

loginctl enable-linger $USER
systemctl --user daemon-reload
systemctl --user enable highlight-bot.service
```

### 7. Set up WiFi

The WiFi page needs NetworkManager, which is the default on Raspberry Pi OS Bookworm and later. Run these once:

```bash
# Turns the WiFi radio on. Use your own country code.
sudo raspi-config nonint do_wifi_country CA

# Optional: gives the Pi the address http://highlightbot.local:8080
sudo raspi-config nonint do_hostname highlightbot
```

The user that runs the bot must be able to use `sudo` without a password. This is the default on Raspberry Pi OS.

See [Connecting the Pi to a new WiFi network](#connecting-the-pi-to-a-new-wifi-network) for how to join a network.

### 8. Install Tailscale (remote access)

Tailscale lets you access the web server from your phone over any network.

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Follow the printed URL to authenticate. The Pi will reconnect automatically on every boot. The web UI is then reachable at `http://<pi-tailscale-ip>:8080`.

### 9. (Optional) Disable the desktop (Not required on Pi OS Lite)

Free up ~400MB of RAM by booting to CLI:

```bash
sudo raspi-config nonint do_boot_behaviour B1
```

### 10. Reboot

```bash
sudo reboot
```

The bot will start automatically on boot.

## Managing the bot

| Action                | Command                                  |
| --------------------- | ---------------------------------------- |
| View processes        | `tmux attach -t highlight-bot`           |
| Switch windows        | `Ctrl-B 0` (jack), `Ctrl-B 1` (app)      |
| Detach (keep running) | `Ctrl-B d`                               |
| Stop                  | `systemctl --user stop highlight-bot`    |
| Start                 | `systemctl --user start highlight-bot`   |
| Restart               | `systemctl --user restart highlight-bot` |
| Status                | `systemctl --user status highlight-bot`  |
| Logs                  | `journalctl --user -u highlight-bot -f`  |

## Guide

Use the web page at `http://<pi-address>:8080` to start and stop recording, save a clip, change the camera settings, and watch, trim, download or delete clips. Clips stay on the Pi until you delete them.

Clips recorded less than 10 minutes apart form a session. On the clips page, **Download zip** saves a whole session as one file, **Delete session** deletes one session and **Delete all** deletes every clip on the page. Both deletes ask first and say how many clips they will remove. A clip saved after you tap the button is kept. An interrupted zip download starts again from the beginning.

On the actual bot, the flashing red light indicates that it's recording. The green light should always be on — if it's not, there's an issue with the script.
When the light is flashing, the bot is always recording and pushing the red button will save the PAST 20 seconds of footage.
When you're done, hold the clip button down until the red light flashes fast a bunch of times. It should then be off (green light on but no flashing red light).
To wake it up, just press the clip button. It should start flashing red again.

## Connecting the Pi to a new WiFi network

You only need a phone. If the Pi finds no internet when it starts, it opens its own WiFi network.

1. Plug in the Pi and wait about 2 minutes.
2. On your phone, join the WiFi network **HighlightBot** with the password **highlights**. If the phone warns that there is no internet, stay connected.
3. Open **http://10.42.0.1:8080/wifi**.
4. Tap your network, type its password and tap **Connect**. For a hidden network, tap **Other network...**.
5. Your phone loses HighlightBot while the Pi switches. Connect the phone to the new network. The page finds the Pi there and shows its new address.

If joining fails, the Pi goes back to the network it was on, or to HighlightBot, within about 2 minutes. Reconnect your phone to it and the page shows the reason.

After joining, the Pi is at `http://<hostname>.local:8080`, for example `http://highlightbot.local:8080`. The page also shows its IP address, for phones that cannot open `.local` addresses. The Tailscale address keeps working on every network with internet.

Good to know:

- The Pi remembers every network it has joined and reconnects to them by itself, also after a restart.
- If the Pi loses its network while running, it opens HighlightBot after about a minute. It then looks for a saved network with internet every 5 minutes, unless a phone is connected to HighlightBot.
- **Switch to Hotspot** on the WiFi page keeps HighlightBot open until you join a network or restart the Pi.
- If the Pi has joined a network but your phone cannot reach it, that network probably blocks devices from seeing each other. If it also has no internet, restart the Pi to get HighlightBot back.
- Networks that need a username or a browser sign-in are not supported.

## Development

The tests need `ffmpeg` but no Raspberry Pi:

```bash
pip install -r requirements-dev.txt
python3 -m pytest
```

The Pi serves the committed `frontend/dist`. Enable the pre-commit hook so it is rebuilt when the frontend changes:

```bash
git config core.hooksPath .githooks
```

## Optimizing Pi Memory Headroom

### Disabling Audio Servers for JACK (Headless Raspberry Pi)

When using JACK for audio recording, PulseAudio and PipeWire can be disabled.

Disable and mask all conflicting audio services:

```bash
systemctl --user disable --now pulseaudio pulseaudio.socket pipewire pipewire-pulse wireplumber
systemctl --user mask pulseaudio pulseaudio.socket pipewire pipewire-pulse wireplumber
```

### Reduce GPU memory

Add to `/boot/firmware/config.txt`:

```ini
gpu_mem=16
```
