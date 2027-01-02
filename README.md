# Highlight Bot

A Raspberry Pi records video and audio in a circular buffer. Press the clip button to save the previous 20 seconds. Clips, snapshots and settings live on the Pi.

## Install on a fresh Pi

Use Raspberry Pi Imager to write **Raspberry Pi OS Lite (64-bit, Trixie)** to a Pi 4. Set a unique hostname, user, WiFi country, WiFi credentials and SSH access in Imager. Connect the CSI camera, GPIO button and LEDs, and USB audio input. Boot the Pi and SSH in as the configured user.

Run this on the Pi after the installer is on GitHub main. It downloads the bootstrap script, installs Git if missing and runs setup. The initial install needs internet and your sudo password.

```bash
curl -fsSLo /tmp/highlight-install.sh https://raw.githubusercontent.com/nathanklassen7/highlight-bot/main/install.sh && bash /tmp/highlight-install.sh
```

For an existing clone, run `cd ~/highlight-bot && ./setup.sh`. Run as the bot user, without prefixing the script with sudo. Setup leaves the hostname and existing WiFi profiles alone. It installs packages, builds a pinned OSC-enabled jack_capture, creates an isolated Python environment with system camera libraries, creates missing config files and enables the user services at boot. The included web build needs no Node installation on the Pi.

Open **http://YOUR-HOSTNAME.local:8080** on the same LAN or use the address from `hostname -I`. The bot starts idle. Press the button once to start recording. No cloud login, Slack credentials or Tailscale installation is needed. Only use trusted networks since the local web interface can view and delete clips and manage WiFi without sign-in.

## Upgrading an older tmux installation

Do this once while idle, before letting the old boot script pull the new branch. Keep a backup of the existing database, clips and configuration. Stop the old service before pulling, so its original stop script is still available.

```bash
cd ~/highlight-bot
systemctl --user stop highlight-bot
git status --short
# If you have edited tracked files, back up those changes before continuing.
git pull --ff-only origin main
./setup.sh
```

If the only local changes are generated environment files, move the old environment aside with `mv env "env.backup-$(date +%s)"` and run `git restore -- env` **before** the first pull on the old revision. The new runtime lives in `.runtime/` and does not use the old virtual environment. If the old script already pulled the change, run setup directly. The installer saves a previous regular user unit as `*.pre-setup` before replacing it. Existing ALSA index settings can stay in place.

## Settings

Copy `.env.example` to `.env` if you want overrides. Use simple systemd environment assignments. Restart with `systemctl --user restart highlight-bot` after editing. Existing settings, `clips/`, `clips.db` and `.env` survive setup. Camera and audio settings are initialized from the default JSON files only when missing.

- Audio selection uses the ALSA ID of the USB capture card. If multiple inputs match, check `arecord -l` and set `SOUND_CARD_INDEX` to an ALSA ID (preferred) or card number. Device zero must have a capture channel. JACK uses normal scheduling when real-time priority is unavailable.
- Set `BT_SHUTTER_DEVICE_NAME` for a different paired remote. Bluetooth is optional.
- Set `HOTSPOT_SSID` and `HOTSPOT_PASSWORD` to customize the defaults below. Use a unique password of 8–63 ASCII characters. The WiFi page displays these credentials to LAN users.
- The bot uses a root-owned helper at `/usr/local/libexec/highlight-bot-wifi` via a dedicated sudoers rule. The account can manage WiFi profiles without an interactive prompt. It does not need unrestricted passwordless sudo.
- Remote access is optional. If you already use Tailscale, the same port works on the Pi’s tailnet address.

## Operating and troubleshooting

Run from `~/highlight-bot`.

| Command | Purpose |
| --- | --- |
| `./doctor.sh` | Check camera enumeration, audio, GPIO, WiFi, disk space, startup and the web API without recording or disconnecting |
| `./doctor.sh --hotspot` | While idle on saved WiFi, switch to the configured hotspot for one minute. SSH disconnects. A separate user timer retries the original profile three times. |
| `systemctl --user status highlight-bot highlight-bot-audio` | Check the Python application and JACK |
| `./stop.sh` / `./start.sh` | Stop or start the bot and audio service |
| `journalctl -b --user-unit=highlight-bot --user-unit=highlight-bot-audio -f` | Follow service logs |
| `systemctl --user start highlight-bot-update` | Check for an update now |
| `journalctl -b --user-unit=highlight-bot-update` | Inspect the last update |
| `journalctl -b --user-unit=highlight-bot-recover` | Inspect hotspot test recovery |

If audio is missing, check `jack_lsp -s default` for `system:capture_1` and check for another audio server holding the card. If the hotspot is missing, verify the country with `sudo iw reg get` and that channel 36 is allowed. If needed set your actual WiFi country through `sudo raspi-config`. An access point without internet is expected. Use Ethernet for recovery if the previous WiFi network is unavailable. Diagnostics cannot confirm LED wiring or recording quality. Make and play a short test clip to verify both picture and sound.

## Updates

The home page shows the running Git revision and latest update result. A user timer checks origin/main, or the branch set in `UPDATE_BRANCH`, 45 seconds after startup. Set `AUTO_UPDATE=0` in `.env` to disable the check. A failed fetch, local edits, or a running recording leaves the current version running. Retry a deferred check manually while idle or at the next boot.

To make one bot follow a different branch, check the branch out while idle and run setup:

```bash
cd ~/highlight-bot
git fetch origin
git switch my-branch
./setup.sh
```

Then set `UPDATE_BRANCH=my-branch` in that bot's `.env`. Other bots keep following main. The updater never switches branches itself. If the checked-out branch and `UPDATE_BRANCH` differ, it skips the update and the home page says so. The branch must contain `UPDATE_BRANCH` support, so rebase or merge older branches first. To go back, switch to main, run setup and remove the setting.

Application updates must fast-forward the followed branch. Avoid force-pushing a branch that a bot follows, because the update fails until you reset the checkout by hand. Updates stage and validate a checkout, reusing the environment when Python and requirements match. If the restarted app fails the HTTP health check, the updater restores the previous commit and Python environment. Interrupted installs leave a recovery marker for the next check. Keep old environments in `.runtime/` available for recovery. Rollback does not revert user data or database changes. For installer, WiFi helper or systemd changes, review the changes and run `git pull --ff-only && ./setup.sh` while idle.

## Guide

Use the web page at `http://<pi-address>:8080` to start and stop recording, save a clip, change the camera settings, and watch, trim, download or delete clips. Clips stay on the Pi until you delete them.

Clips recorded less than 10 minutes apart form a session. On the clips page, **Download zip** saves a whole session as one file, **Delete session** deletes one session and **Delete all** deletes every clip on the page. Both deletes ask first and say how many clips they will remove. A clip saved after you tap the button is kept. An interrupted zip download starts again from the beginning.

On the actual bot, the flashing red light indicates that it's recording. The green light should always be on — if it's not, there's an issue with the script.
When the light is flashing, the bot is always recording and pushing the red button will save the PAST 20 seconds of footage.
When you're done, hold the clip button down until the red light flashes fast a bunch of times. It should then be off (green light on but no flashing red light).
To wake it up, just press the clip button. It should start flashing red again.

## Connecting the Pi to a new WiFi network

If the Pi has neither WiFi nor Ethernet for about a minute, it opens its own 5 GHz WiFi network on channel 36. Use a phone that supports 5 GHz WiFi to join it.

1. Plug in the Pi and wait about 2 minutes.
2. On your phone, join the WiFi network **HighlightBot** with the password **highlights**. If the phone warns that there is no internet, stay connected.
3. Open **http://10.42.0.1:8080/wifi**.
4. Tap your network, type its password and tap **Connect**. For a hidden network, tap **Other network...**.
5. Your phone loses HighlightBot while the Pi switches. Connect the phone to the new network. The page finds the Pi there and shows its new address.

If joining fails, the Pi goes back to the network it was on, or to HighlightBot, within about 2 minutes. Reconnect your phone to it and the page shows the reason.

After joining, the Pi is at `http://<hostname>.local:8080`, for example `http://highlightbot.local:8080`. The page also shows its IP address, for phones that cannot open `.local` addresses.

Good to know:

- The Pi remembers every network it has joined and reconnects to them by itself, also after a restart.
- If the Pi loses its network while running, it opens HighlightBot after about a minute. It then looks for a saved network every 5 minutes, unless a phone is connected to HighlightBot.
- **Switch to Hotspot** on the WiFi page keeps HighlightBot open until you join a network or restart the Pi.
- If the Pi has joined a network but your phone cannot reach it, that network probably blocks devices from seeing each other. A working LAN is kept even if internet is unavailable. Use Ethernet or the WiFi page to change networks.
- Networks that need a username or a browser sign-in are not supported.

## Development

Pull requests run Python tests and rebuild the frontend. Use Python 3.11+ and FFmpeg locally. The tests simulate Pi hardware.

```bash
pip install -r requirements-dev.txt
python3 -m pytest
```

The Pi serves the committed `frontend/dist`. Enable the pre-commit hook so it is rebuilt when the frontend changes:

```bash
git config core.hooksPath .githooks
```
