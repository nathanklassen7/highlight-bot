"""A stand-in for the system commands that network_utils runs.

Pass `FakeNetwork().run` to WifiManager in place of run_command. It models one
radio, saved profiles and nearby networks. Output and error texts are copied
from NetworkManager 1.42, the version in Raspberry Pi OS Bookworm.
"""
import re

HOTSPOT_UUID = 'hotspot-uuid'


def escape_terse(value):
    return value.replace('\\', '\\\\').replace(':', '\\:')


class FakeNetwork:
    def __init__(self):
        self.now = 0
        self.air = {}
        self.profiles = {}
        self.active = None
        self.ethernet = False
        self.hotspot_failures = 0
        self.hotspot_clients = ''
        self.commands = []
        self._files = {}

    # --- Test setup

    def add_network(self, ssid, password=None, security=None, dhcp=True, internet=True,
                    signal=80, hidden=False):
        self.air[ssid] = {
            'password': password, 'dhcp': dhcp, 'internet': internet, 'signal': signal,
            'security': security or ('WPA2' if password else ''), 'hidden': hidden,
        }

    def add_saved(self, ssid, password=None, name=None, uuid=None):
        uuid = uuid or f'saved-{len(self.profiles)}'
        self.profiles[uuid] = {
            'name': name or ssid, 'ssid': ssid, 'password': password,
            'hidden': False, 'autoconnect': True, 'on_disk': True, 'ap': False,
        }
        return uuid

    def sleep(self, seconds):
        self.now += seconds

    def clock(self):
        return self.now

    @property
    def on(self):
        return self.profiles[self.active]['ssid'] if self.active else None

    # --- The seam

    def run(self, args, stdin=None, timeout=15):
        self.commands.append(' '.join(args))
        args = [arg for arg in args if arg not in ('sudo', '-n')]
        self._drop_if_gone()
        if args[0] == 'ping':
            return (0 if self._has_internet() else 1), '', ''
        if args[0] == 'iw':
            return 0, self.hotspot_clients, ''
        if args[0] == 'profile':
            import json
            from wifi_helper import profile_file
            self._files[args[1]] = profile_file(args[1], *json.loads(stdin))
            return self._load(args[1])
        command = ' '.join(args[1:])
        for pattern, handler in (
            (r'.*connection load (.*)', self._load),
            (r'.*connection up uuid (\S+)', self._up),
            (r'.*connection down uuid (\S+)', self._down),
            (r'.*connection delete uuid (\S+)', self._delete),
            (r'.*connection modify uuid (\S+) connection.autoconnect yes', self._modify),
            (r'.*connection show uuid (\S+)', self._show_profile),
            (r'.*connection show', self._list_profiles),
            (r'.*device wifi list.*', self._scan),
            (r'.*device wifi hotspot.*', self._hotspot),
            (r'.*device show wlan0', self._show_device),
            (r'.*TYPE,STATE device', self._devices),
            (r'radio wifi on', lambda: (0, '', '')),
        ):
            match = re.fullmatch(pattern, command)
            if match:
                return handler(*match.groups())
        raise AssertionError(f'Unexpected command: {args}')

    # --- nmcli behavior

    def _drop_if_gone(self):
        if self.active and not self.profiles[self.active]['ap'] and self.on not in self.air:
            self.active = None

    def _has_internet(self):
        if self.ethernet:
            return True
        return bool(self.active) and self.air.get(self.on, {}).get('internet', False)

    def _load(self, path):
        fields = dict(
            line.split('=', 1) for line in self._files.pop(path).splitlines() if '=' in line)
        ssid = bytes(int(b) for b in fields['ssid'].split(';') if b).decode()
        password = fields.get('psk')
        if password is not None:
            password = re.sub(r'\\(.)', lambda m: ' ' if m[1] == 's' else m[1], password)
        self.profiles[fields['uuid']] = {
            'name': ssid, 'ssid': ssid, 'password': password,
            'hidden': fields['hidden'] == 'true', 'autoconnect': False,
            'on_disk': False, 'ap': False,
        }
        return 0, '', ''

    def _up(self, uuid):
        profile = self.profiles[uuid]
        network = self.air.get(profile['ssid'])
        self.active = None
        if not network or (network['hidden'] and not profile['hidden']):
            self.now += 25
            return 4, '', 'Error: Connection activation failed: ' \
                          'The Wi-Fi network could not be found\n'
        if network['password'] != profile['password']:
            self.now += 10
            return 4, '', 'Error: Connection activation failed: ' \
                          'Secrets were required, but not provided\n'
        if not network['dhcp']:
            self.now += 45
            return 4, '', 'Error: Connection activation failed: IP configuration could not ' \
                          'be reserved (no available address, timeout, etc.)\n'
        self.active = uuid
        return 0, '', ''

    def _down(self, uuid):
        if self.active != uuid:
            return 10, '', f"Error: '{uuid}' is not an active connection.\n"
        self.active = None
        return 0, '', ''

    def _hotspot(self):
        if self.hotspot_failures:
            self.hotspot_failures -= 1
            return 4, '', 'Error: Device busy\n'
        self.profiles[HOTSPOT_UUID] = {
            'name': 'Hotspot', 'ssid': 'HighlightBot', 'password': 'highlights',
            'hidden': False, 'autoconnect': False, 'on_disk': True, 'ap': True,
        }
        self.active = HOTSPOT_UUID
        return 0, '', ''

    def _delete(self, uuid):
        del self.profiles[uuid]
        if self.active == uuid:
            self.active = None
        return 0, '', ''

    def _modify(self, uuid):
        self.profiles[uuid].update(autoconnect=True, on_disk=True)
        return 0, '', ''

    def _show_profile(self, uuid):
        profile = self.profiles[uuid]
        return 0, (
            f"802-11-wireless.ssid:{profile['ssid']}\n"
            f"802-11-wireless.mode:{'ap' if profile['ap'] else 'infrastructure'}\n"
            f"802-11-wireless.hidden:{'yes' if profile['hidden'] else 'no'}\n"), ''

    def _list_profiles(self):
        rows = ''.join(f'{uuid}:802-11-wireless\n' for uuid in self.profiles)
        return 0, 'lo-uuid:loopback\n' + rows, ''

    def _scan(self):
        if self.active == HOTSPOT_UUID:
            return 0, 'HighlightBot:0:WPA2\n', ''
        return 0, ''.join(
            f"{escape_terse('' if n['hidden'] else ssid)}:{n['signal']}:{n['security']}\n"
            for ssid, n in self.air.items()), ''

    def _show_device(self):
        if not self.active:
            return 0, 'GENERAL.STATE:30 (disconnected)\nGENERAL.CONNECTION:\n' \
                      'GENERAL.CON-UUID:\n', ''
        address = '10.42.0.1/24' if self.active == HOTSPOT_UUID else '192.168.1.23/24'
        return 0, (
            f"GENERAL.STATE:100 (connected)\nGENERAL.CONNECTION:{self.on}\n"
            f'GENERAL.CON-UUID:{self.active}\nIP4.ADDRESS[1]:{address}\n'), ''

    def _devices(self):
        ethernet = 'connected' if self.ethernet else 'unavailable'
        return 0, f'loopback:connected (externally)\nwifi:disconnected\nethernet:{ethernet}\n', ''
