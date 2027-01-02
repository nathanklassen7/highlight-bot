#!/usr/bin/python3 -I
"""Installed root-owned. Accept only the bot's specific wlan0 operations on stdin."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

WIFI_DEVICE = 'wlan0'
MEMORY_PROFILES = Path('/run/NetworkManager/system-connections')


def check_credentials(ssid, password):
    """Raise ValueError for input that no network could accept."""
    if not 1 <= len(ssid.encode()) <= 32:
        raise ValueError('Network names are 1 to 32 characters long.')
    if any(ord(char) < 32 for char in ssid + password):
        raise ValueError('The network name or password has an invalid character.')
    is_raw_key = re.fullmatch(r'[0-9a-fA-F]{64}', password)
    if password and not is_raw_key and not 8 <= len(password.encode()) <= 63:
        raise ValueError('WiFi passwords are 8 to 63 characters long.')


def profile_file(profile_uuid, ssid, password, hidden, key_type):
    """Build a NetworkManager profile. `key_type` is None for open networks."""
    def escape(value):
        value = value.replace('\\', '\\\\')
        return '\\s' + value[1:] if value.startswith(' ') else value

    lines = [
        '[connection]', f'id={escape(ssid)}', f'uuid={profile_uuid}', 'type=wifi',
        f'interface-name={WIFI_DEVICE}', 'autoconnect=false',
        # The SSID as byte values, which needs no escaping.
        '[wifi]', 'mode=infrastructure', 'ssid=' + ''.join(f'{b};' for b in ssid.encode()),
        f'hidden={str(hidden).lower()}',
        '[ipv4]', 'method=auto', '[ipv6]', 'method=auto',
    ]
    if key_type:
        lines += ['[wifi-security]', f'key-mgmt={key_type}', f'psk={escape(password)}']
    return '\n'.join(lines) + '\n'


def valid_uuid(value):
    return str(uuid.UUID(value)) == value


def command(args, data):
    """Build a fixed argv. Never accept caller-supplied paths or keyfile text."""
    nm = '/usr/bin/nmcli'
    match args:
        case ['check']:
            return [nm, 'radio', 'wifi']
        case ['iw', 'dev', 'wlan0', 'station', 'dump']:
            return ['/usr/sbin/iw', *args[1:]]
        case ['profile', uid] if valid_uuid(uid):
            ssid, password, hidden, key = json.loads(data)
            check_credentials(ssid, password)
            if key not in (None, 'wpa-psk', 'sae') or type(hidden) is not bool:
                raise ValueError
            path = MEMORY_PROFILES / f'{uid}.nmconnection'
            MEMORY_PROFILES.mkdir(exist_ok=True, mode=0o700)
            with path.open('x') as f:
                f.write(profile_file(uid, ssid, password, hidden, key))
            return [nm, 'connection', 'load', str(path)]
        case ['nmcli', 'radio', 'wifi', 'on']:
            pass
        case ['nmcli', '-t', '-f', 'SSID,SIGNAL,SECURITY', 'device', 'wifi',
              'list', 'ifname', 'wlan0', '--rescan', 'yes' | 'auto']:
            pass
        case ['nmcli', 'device', 'wifi', 'hotspot', 'ifname', 'wlan0', 'con-name',
              'Hotspot', 'ssid', ssid, 'band', 'a', 'channel', '36', 'password', password] if password:
            check_credentials(ssid, password)
        case ['nmcli', 'connection', 'delete' | 'down', 'uuid', uid] | \
             ['nmcli', '-w', '75', 'connection', 'up', 'uuid', uid] | \
             ['nmcli', 'connection', 'modify', 'uuid', uid, 'connection.autoconnect', 'yes']:
            if not valid_uuid(uid):
                raise ValueError
            kind = subprocess.check_output(
                [nm, '-g', 'connection.type', 'connection', 'show', 'uuid', uid],
                text=True).strip()
            if kind != '802-11-wireless':
                raise ValueError
        case _:
            raise ValueError
    return [nm, *args[1:]]


if __name__ == '__main__':
    os.umask(0o077)
    try:
        argv = command(*json.loads(sys.stdin.read(4096)))
    except (ValueError, TypeError, AttributeError):
        sys.exit('Invalid WiFi request')
    os.execve(argv[0], argv, {'LC_ALL': 'C.UTF-8', 'PATH': '/usr/sbin:/usr/bin'})
