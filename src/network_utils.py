"""Joining WiFi networks, and the setup hotspot the Pi falls back to.

The Pi has one radio, so it is either on a network or running its hotspot, and
it cannot scan while the hotspot is up. Every operation here ends with the Pi on
a network or on the hotspot.

`run_command` is the only place that touches the system. Tests pass a stand-in.

Run as a script, this file opens the hotspot (start.sh does this at boot).
"""
import json
import logging
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from threading import Lock, Thread

logger = logging.getLogger(__name__)

WIFI_DEVICE = 'wlan0'
HOTSPOT_NAME = 'Hotspot'
HOTSPOT_SSID = 'HighlightBot'
HOTSPOT_PASSWORD = 'highlights'
WEB_PORT = 8080
# NetworkManager forgets profiles in this folder at reboot.
MEMORY_PROFILES = '/run/NetworkManager/system-connections'
SCAN_CACHE = Path(__file__).parent.parent / 'wifi_networks.json'

# Lets the HTTP response reach the phone before the hotspot carrying it closes.
REPLY_DELAY = 2
# NetworkManager gives up on association after 25 s and on DHCP after 45 s.
JOIN_TIMEOUT = 75
WATCH_INTERVAL = 10
LOST_NETWORK_GRACE = 60
RETURN_INTERVAL = 5 * 60


def run_command(args, stdin=None, timeout=15):
    """Run a system command. Returns (exit code, stdout, stderr)."""
    # nmcli replaces non-ASCII characters in SSIDs with "?" outside a UTF-8
    # locale, and join failures are recognised by their English text.
    command = ['env', 'LC_ALL=C.UTF-8', *args]
    try:
        result = subprocess.run(
            command, input=stdin or '', capture_output=True, text=True,
            errors='replace', timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 124, '', 'timed out'
    return result.returncode, result.stdout, result.stderr


class WifiError(Exception):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


class WifiBusy(Exception):
    pass


def split_terse(line):
    r"""Split a line of `nmcli -t` output, which escapes ":" and "\" in values."""
    fields = ['']
    chars = iter(line)
    for char in chars:
        if char == '\\':
            fields[-1] += next(chars, '')
        elif char == ':':
            fields.append('')
        else:
            fields[-1] += char
    return fields


def classify_security(security):
    if '802.1X' in security:
        return 'enterprise'
    if 'WPA' in security:
        return 'password'
    if security and security != 'OWE-TM':
        return 'unsupported'
    return 'open'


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


def explain_failure(ssid, code, error):
    """Turn a failed `nmcli connection up` into a WifiError."""
    if 'Secrets were required' in error:
        return WifiError('wrong_password', f'The password for "{ssid}" was not accepted.')
    if 'could not be found' in error:
        return WifiError('not_found', f'"{ssid}" is out of range, or its name is misspelled.')
    if 'IP configuration' in error:
        return WifiError(
            'no_address',
            f'"{ssid}" accepted the Pi but did not give it an address. '
            'Restarting that router may help.')
    if code in (3, 124):
        return WifiError('timeout', f'"{ssid}" did not answer in time. The signal may be weak.')
    return WifiError(
        'refused', f'"{ssid}" refused the connection. Check the password and the signal.')


class WifiManager:
    def __init__(self, run=run_command, sleep=time.sleep, clock=time.monotonic,
                 scan_cache=SCAN_CACHE):
        self._run = run
        self._sleep = sleep
        self._clock = clock
        self._scan_cache = scan_cache
        self._lock = Lock()
        self._busy = None
        self._last_join = None
        self._hotspot_requested = False
        self._lost_since = None
        self._next_return = 0

    # --- What the web page uses -------------------------------------------

    def status(self):
        active = self._active()
        urls = [f'http://{socket.gethostname()}.local:{WEB_PORT}']
        if active['ip']:
            urls.append(f'http://{active["ip"]}:{WEB_PORT}')
        last_join = self._last_join and {
            **self._last_join,
            'seconds_ago': int(self._clock() - self._last_join['at']),
        }
        return {
            'mode': active['mode'],
            'ssid': active['ssid'],
            'urls': urls,
            'hotspot': {'ssid': HOTSPOT_SSID, 'password': HOTSPOT_PASSWORD},
            'busy': self._busy,
            'last_join': last_join,
        }

    def networks(self):
        """Networks from the last scan, plus saved ones that it did not see."""
        active = self._active()
        if active['mode'] != 'hotspot' and not self._busy:
            found = self._scan(rescan='auto')
        else:
            found = self._load_scan()
        saved = {profile['ssid'] for profile in self._saved_profiles()}
        listed = [{**network, 'saved': network['ssid'] in saved} for network in found]
        seen = {network['ssid'] for network in found}
        listed += [
            {'ssid': ssid, 'signal': None, 'security': None, 'saved': True}
            for ssid in sorted(saved - seen)
        ]
        return listed

    def join(self, ssid, password='', hidden=False):
        """Start joining a network. Returns the id that `last_join` will carry."""
        check_credentials(ssid, password)
        join_id = uuid.uuid4().hex
        self._start('joining', ssid, self._join, join_id, ssid, password, hidden)
        return join_id

    def request_hotspot(self):
        self._start('hotspot', None, self._switch_to_hotspot)

    def request_scan(self):
        self._start('scanning', None, self._rescan)

    def forget(self, ssid):
        self._start('forgetting', ssid, self._forget, ssid)

    # --- Operations, one at a time ----------------------------------------

    def _begin(self, action, ssid=None):
        with self._lock:
            if self._busy:
                raise WifiBusy('The Pi is already changing its WiFi. Try again in a minute.')
            self._busy = {'action': action, 'ssid': ssid}

    def _start(self, action, ssid, operation, *args):
        self._begin(action, ssid)
        Thread(target=self._finish, args=(operation, *args), daemon=True).start()

    def _finish(self, operation, *args):
        try:
            operation(*args)
        except Exception:
            logger.exception('WiFi operation failed')
        finally:
            self._lost_since = None
            self._busy = None

    def _join(self, join_id, ssid, password, hidden):
        self._last_join = None
        self._sleep(REPLY_DELAY)
        previous = self._active()
        added = None
        failure = None
        try:
            self._close_hotspot()
            network = self._look_for(ssid, hidden)
            hidden = network is None
            saved = [p['uuid'] for p in self._saved_profiles() if p['ssid'] == ssid]
            if saved and not password:
                profile = saved[0]
            else:
                profile = added = self._add_profile(ssid, password, hidden, network)
            self._activate(ssid, profile)
        except WifiError as error:
            failure = error
        except Exception:
            logger.exception('Joining WiFi failed')
            failure = WifiError('error', f'Something went wrong while joining "{ssid}".')

        if failure:
            if added:
                self._nmcli('connection', 'delete', 'uuid', added, root=True)
            now_on = self._restore(previous)
            logger.warning('Could not join "%s" (%s). Now on %s.', ssid, failure.reason, now_on)
            self._record_join(join_id, ssid, now_on, failure.reason, str(failure))
            return

        self._hotspot_requested = False
        warning = None
        if added and not self._keep_profile(added, ssid):
            warning = ('not_saved', 'The Pi could not save this network, so it will '
                                    'need to be joined again after a restart.')
        elif not self._has_internet():
            warning = ('no_internet', 'This network has no internet access. It may need '
                                      'a browser sign-in, which the Pi cannot do.')
        logger.info('Joined "%s"%s', ssid, f' ({warning[0]})' if warning else '')
        self._record_join(join_id, ssid, ssid, *(warning or (None, None)), ok=True)

    def _record_join(self, join_id, ssid, now_on, reason, message, ok=False):
        self._last_join = {
            'id': join_id, 'ssid': ssid, 'ok': ok, 'reason': reason,
            'message': message, 'now_on': now_on, 'at': self._clock(),
        }

    def _switch_to_hotspot(self):
        self._sleep(REPLY_DELAY)
        self._hotspot_requested = True
        self.open_hotspot()

    def _rescan(self):
        self._sleep(REPLY_DELAY)
        on_hotspot = self._active()['mode'] == 'hotspot'
        try:
            self._close_hotspot()
            self._scan()
        finally:
            if on_hotspot:
                self._raise_hotspot()

    def _forget(self, ssid):
        active = self._active()
        was_active = active['mode'] == 'connected' and active['ssid'] == ssid
        if was_active:
            self._sleep(REPLY_DELAY)
        for profile in self._saved_profiles():
            if profile['ssid'] == ssid:
                self._nmcli('connection', 'delete', 'uuid', profile['uuid'], root=True)
        if was_active:
            self.open_hotspot()

    def open_hotspot(self):
        """Refresh the list of networks while the radio is free, then open the hotspot."""
        if self._active()['mode'] != 'hotspot':
            self._scan()
        return self._raise_hotspot()

    # --- Staying reachable ------------------------------------------------

    def watch(self):
        """Open the hotspot when the network is lost, and go back when it returns."""
        while True:
            self._sleep(WATCH_INTERVAL)
            try:
                self._check()
            except Exception:
                logger.exception('WiFi check failed')

    def _check(self):
        if self._busy:
            return
        now = self._clock()
        mode = self._active()['mode']

        if mode == 'disconnected' and not self._has_ethernet():
            if self._lost_since is None:
                self._lost_since = now
            if now - self._lost_since >= LOST_NETWORK_GRACE:
                logger.warning('No WiFi for %d s, opening the hotspot', now - self._lost_since)
                self._begin('hotspot')
                self._finish(self.open_hotspot)
                self._hotspot_requested = False
                self._next_return = self._clock() + RETURN_INTERVAL
            return

        self._lost_since = None
        if mode != 'hotspot':
            self._next_return = 0
        elif not self._next_return:
            self._next_return = now + RETURN_INTERVAL
        elif now >= self._next_return and not self._hotspot_requested:
            self._next_return = now + RETURN_INTERVAL
            if self._saved_profiles() and not self._hotspot_in_use():
                self._begin('returning')
                self._finish(self._return_to_saved_network)

    def _return_to_saved_network(self):
        try:
            self._close_hotspot()
            signal = {n['ssid']: n['signal'] for n in self._scan()}
            candidates = [p for p in self._saved_profiles() if p['hidden'] or p['ssid'] in signal]
            candidates.sort(key=lambda p: signal.get(p['ssid'], 0), reverse=True)
            for profile in candidates:
                try:
                    self._activate(profile['ssid'], profile['uuid'])
                except WifiError as error:
                    logger.info('Could not return to a saved network: %s', error)
                    continue
                # Same rule as start.sh: without internet the Pi may be
                # unreachable there, so the hotspot is the safer place.
                if self._has_internet():
                    logger.info('Back on "%s"', profile['ssid'])
                    return
        except Exception:
            logger.exception('Returning to a saved network failed')
        self._raise_hotspot()

    def _restore(self, previous):
        """Go back to where the Pi was. Returns the network name, or None if all failed."""
        if previous['mode'] == 'connected':
            active = self._active()
            if active['uuid'] == previous['uuid']:
                return previous['ssid']
            try:
                self._activate(previous['ssid'], previous['uuid'])
                return previous['ssid']
            except WifiError as error:
                logger.warning('Could not go back to the previous network: %s', error)
        return HOTSPOT_SSID if self._raise_hotspot() else None

    def _raise_hotspot(self):
        for _ in range(3):
            self._nmcli('radio', 'wifi', 'on', root=True)
            code, _, error = self._nmcli(
                'device', 'wifi', 'hotspot', 'ifname', WIFI_DEVICE, 'con-name', HOTSPOT_NAME,
                'ssid', HOTSPOT_SSID, 'password', HOTSPOT_PASSWORD, root=True, timeout=30)
            if code == 0:
                return True
            logger.error('Could not open the hotspot: %s', error.strip())
            self._sleep(3)
        return False

    def _close_hotspot(self):
        active = self._active()
        if active['mode'] == 'hotspot':
            self._nmcli('connection', 'down', 'uuid', active['uuid'], root=True)

    # --- nmcli ------------------------------------------------------------

    def _nmcli(self, *args, root=False, stdin=None, timeout=15):
        prefix = ['sudo', '-n'] if root else []
        return self._run([*prefix, 'nmcli', *args], stdin=stdin, timeout=timeout)

    def _active(self):
        code, output, error = self._nmcli(
            '-t', '-f', 'GENERAL.STATE,GENERAL.CONNECTION,GENERAL.CON-UUID,IP4.ADDRESS',
            'device', 'show', WIFI_DEVICE)
        if code != 0:
            logger.warning('Could not read the WiFi state: %s', error.strip())
        fields = {}
        for line in output.splitlines():
            key, _, value = line.partition(':')
            fields.setdefault(key, value)
        active = {'mode': 'disconnected', 'ssid': None, 'uuid': None, 'ip': None}
        if not fields.get('GENERAL.STATE', '').startswith('100'):
            return active
        active['uuid'] = fields.get('GENERAL.CON-UUID')
        active['ip'] = fields.get('IP4.ADDRESS[1]', '').split('/')[0] or None
        profile = self._read_profile(active['uuid'])
        active['mode'] = 'hotspot' if profile['is_hotspot'] else 'connected'
        active['ssid'] = None if profile['is_hotspot'] else profile['ssid']
        return active

    def _read_profile(self, profile_uuid):
        _, output, _ = self._nmcli(
            '-t', '-e', 'no', '-f',
            '802-11-wireless.ssid,802-11-wireless.mode,802-11-wireless.hidden',
            'connection', 'show', 'uuid', profile_uuid)
        fields = dict(line.partition(':')[::2] for line in output.splitlines())
        return {
            'uuid': profile_uuid,
            'ssid': fields.get('802-11-wireless.ssid'),
            'is_hotspot': fields.get('802-11-wireless.mode') == 'ap',
            'hidden': fields.get('802-11-wireless.hidden') == 'yes',
        }

    def _saved_profiles(self):
        _, output, _ = self._nmcli('-t', '-f', 'UUID,TYPE', 'connection', 'show')
        rows = [split_terse(line) for line in output.splitlines()]
        profiles = [self._read_profile(row[0]) for row in rows if row[1] == '802-11-wireless']
        return [p for p in profiles if p['ssid'] and not p['is_hotspot']]

    def _has_ethernet(self):
        _, output, _ = self._nmcli('-t', '-f', 'TYPE,STATE', 'device')
        return 'ethernet:connected' in output.splitlines()

    def _has_internet(self):
        for _ in range(3):
            code, _, _ = self._run(['ping', '-c', '1', '-W', '2', '8.8.8.8'], timeout=5)
            if code == 0:
                return True
            self._sleep(1)
        return False

    def _hotspot_in_use(self):
        code, output, _ = self._run(
            ['sudo', '-n', 'iw', 'dev', WIFI_DEVICE, 'station', 'dump'], timeout=5)
        return code != 0 or bool(output.strip())

    def _scan(self, rescan='yes'):
        """Scan and remember the result, strongest first. Needs the hotspot closed."""
        code, output, error = self._nmcli(
            '-t', '-f', 'SSID,SIGNAL,SECURITY', 'device', 'wifi', 'list',
            'ifname', WIFI_DEVICE, '--rescan', rescan, root=True, timeout=30)
        if code != 0:
            logger.warning('WiFi scan failed: %s', error.strip())
        strongest = {}
        for line in output.splitlines():
            ssid, signal, security = split_terse(line)
            if ssid in ('', HOTSPOT_SSID):
                continue
            network = {'ssid': ssid, 'signal': int(signal), 'security': classify_security(security)}
            # WPA3-only networks need a different key type from all others.
            network['wpa3_only'] = 'WPA3' in security.split() and 'WPA2' not in security.split()
            if ssid not in strongest or network['signal'] > strongest[ssid]['signal']:
                strongest[ssid] = network
        found = sorted(strongest.values(), key=lambda n: -n['signal'])
        if found:
            self._scan_cache.write_text(json.dumps(found))
        return found

    def _load_scan(self):
        try:
            return json.loads(self._scan_cache.read_text())
        except (OSError, ValueError):
            return []

    def _look_for(self, ssid, hidden):
        """Find a network in a fresh scan. A hidden one that does not show up is None."""
        # The first scan after closing the hotspot often misses networks.
        for attempt in range(3):
            if attempt:
                self._sleep(3)
            network = next((n for n in self._scan() if n['ssid'] == ssid), None)
            if network:
                if network['security'] == 'enterprise':
                    raise WifiError('unsupported', f'"{ssid}" needs a username as well as a '
                                                   'password, which the Pi does not support.')
                if network['security'] == 'unsupported':
                    raise WifiError('unsupported', f'"{ssid}" uses a security type that the '
                                                   'Pi does not support.')
                return network
        if hidden:
            return None
        raise WifiError('not_found', f'"{ssid}" is out of range.')

    def _add_profile(self, ssid, password, hidden, network):
        """Add a profile that lives in memory, so an interrupted join leaves nothing behind."""
        needs_password = network['security'] == 'password' if network else bool(password)
        if needs_password and not password:
            raise WifiError('password_needed', f'"{ssid}" needs a password.')
        key_type = None
        if needs_password:
            key_type = 'sae' if network and network['wpa3_only'] else 'wpa-psk'
        profile_uuid = str(uuid.uuid4())
        path = f'{MEMORY_PROFILES}/{profile_uuid}.nmconnection'
        # The profile goes in on stdin because it holds the password: sudo logs
        # every command line, and any user can read another process's arguments.
        code, _, error = self._run(
            ['sudo', '-n', 'install', '-m', '600', '/dev/stdin', path],
            stdin=profile_file(profile_uuid, ssid, password, hidden, key_type))
        if code == 0:
            code, _, error = self._nmcli('connection', 'load', path, root=True)
        if code != 0:
            logger.error('Could not add a WiFi profile: %s', error.strip())
            raise WifiError('error', f'The Pi could not set up "{ssid}".')
        return profile_uuid

    def _activate(self, ssid, profile_uuid):
        code, _, error = self._nmcli(
            '-w', str(JOIN_TIMEOUT), 'connection', 'up', 'uuid', profile_uuid,
            root=True, timeout=JOIN_TIMEOUT + 10)
        if code != 0:
            raise explain_failure(ssid, code, error)

    def _keep_profile(self, profile_uuid, ssid):
        """Save a profile that worked and drop older ones for the same network."""
        code, _, error = self._nmcli(
            'connection', 'modify', 'uuid', profile_uuid, 'connection.autoconnect', 'yes',
            root=True)
        if code != 0:
            logger.error('Could not save the WiFi profile: %s', error.strip())
            return False
        for profile in self._saved_profiles():
            if profile['ssid'] == ssid and profile['uuid'] != profile_uuid:
                self._nmcli('connection', 'delete', 'uuid', profile['uuid'], root=True)
        return True


wifi = WifiManager()


def start_watchdog():
    if shutil.which('nmcli') is None:
        logger.warning('nmcli not found, so WiFi is not being watched')
        return
    Thread(target=wifi.watch, daemon=True).start()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    sys.exit(0 if wifi.open_hotspot() else 1)
