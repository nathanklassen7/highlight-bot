import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from fake_network import HOTSPOT_UUID, FakeNetwork  # noqa: E402
from network_utils import WifiBusy, WifiManager, split_terse  # noqa: E402

TRICKY_SSID = 'Joe\'s Café: $5 \\ "Best"'
TRICKY_PASSWORD = ' p@ss\\ "w: ord#;$(x) '


class WifiTest(unittest.TestCase):
    def setUp(self):
        self.net = FakeNetwork()
        self.net.add_network('Office', 'office-pass')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.wifi = WifiManager(
            self.net.run, self.net.sleep, self.net.clock, Path(folder.name) / 'scan.json')
        # Run operations inline so that each test is deterministic.
        self.wifi._start = self._run_inline

    def _run_inline(self, action, ssid, operation, *args):
        self.wifi._begin(action, ssid)
        self.wifi._finish(operation, *args)

    def join(self, ssid, password='', hidden=False):
        join_id = self.wifi.join(ssid, password, hidden)
        result = self.wifi.status()['last_join']
        self.assertEqual(result['id'], join_id)
        return result

    def watch_for(self, seconds):
        end = self.net.now + seconds
        while self.net.now < end:
            self.net.sleep(10)
            self.wifi._check()


class JoinTest(WifiTest):
    def test_join_from_hotspot_is_saved(self):
        self.wifi.open_hotspot()
        result = self.join('Office', 'office-pass')
        self.assertTrue(result['ok'])
        self.assertIsNone(result['message'])
        self.assertEqual(self.net.on, 'Office')
        profile = self.net.profiles[self.net.active]
        self.assertTrue(profile['autoconnect'] and profile['on_disk'])
        self.assertIn('http://192.168.1.23:8080', self.wifi.status()['urls'])

    def test_wrong_password_returns_to_hotspot(self):
        self.wifi.open_hotspot()
        result = self.join('Office', 'wrong-pass')
        self.assertEqual((result['ok'], result['reason']), (False, 'wrong_password'))
        self.assertEqual(result['now_on'], 'HighlightBot')
        self.assertEqual(self.net.active, HOTSPOT_UUID)
        self.assertEqual(list(self.net.profiles), [HOTSPOT_UUID])

    def test_wrong_password_returns_to_previous_network(self):
        self.net.add_network('Venue', 'venue-pass')
        self.join('Office', 'office-pass')
        result = self.join('Venue', 'wrong-pass')
        self.assertEqual((result['reason'], result['now_on']), ('wrong_password', 'Office'))
        self.assertEqual(self.net.on, 'Office')

    def test_typo_keeps_the_saved_password(self):
        self.join('Office', 'office-pass')
        self.assertFalse(self.join('Office', 'typo-typo')['ok'])
        self.wifi.open_hotspot()
        self.assertTrue(self.join('Office')['ok'])

    def test_new_password_replaces_the_saved_one(self):
        self.net.add_saved('Office', 'old-password', name='preconfigured')
        self.assertTrue(self.join('Office', 'office-pass')['ok'])
        saved = [p for p in self.net.profiles.values() if not p['ap']]
        self.assertEqual([p['password'] for p in saved], ['office-pass'])

    def test_hotspot_if_the_previous_network_is_gone_too(self):
        self.net.add_network('Venue', 'venue-pass')
        self.join('Office', 'office-pass')
        activate = self.wifi._activate

        def office_disappears(*args):
            self.net.air.pop('Office', None)
            activate(*args)

        self.wifi._activate = office_disappears
        self.assertEqual(self.join('Venue', 'wrong-pass')['now_on'], 'HighlightBot')

    def test_out_of_range_does_not_leave_the_current_network(self):
        self.join('Office', 'office-pass')
        self.net.commands.clear()
        result = self.join('Nowhere', 'some-password')
        self.assertEqual((result['reason'], result['now_on']), ('not_found', 'Office'))
        self.assertFalse([c for c in self.net.commands if 'connection up' in c])

    def test_similar_names_are_different_networks(self):
        self.net.add_network('Home-Guest')
        self.net.add_network('Home', 'home-pass')
        self.assertTrue(self.join('Home-Guest')['ok'])
        result = self.join('Home', 'wrong-pass')
        self.assertEqual((result['ok'], result['now_on']), (False, 'Home-Guest'))

    def test_hotspot_is_created_if_the_pi_never_had_one(self):
        self.assertNotIn(HOTSPOT_UUID, self.net.profiles)
        self.assertEqual(self.join('Office', 'wrong-pass')['now_on'], 'HighlightBot')
        self.assertEqual(self.net.active, HOTSPOT_UUID)

    def test_hotspot_uses_5ghz_channel_36(self):
        self.wifi.open_hotspot()
        command = next(cmd for cmd in self.net.commands if 'device wifi hotspot' in cmd)
        self.assertIn('band a', command)
        self.assertIn('channel 36', command)

    def test_no_address(self):
        self.net.add_network('Broken', 'broken-pass', dhcp=False)
        self.wifi.open_hotspot()
        result = self.join('Broken', 'broken-pass')
        self.assertEqual((result['reason'], result['now_on']), ('no_address', 'HighlightBot'))

    def test_open_hidden_and_enterprise_networks(self):
        self.net.add_network('Open')
        self.net.add_network('Secret', 'secret-pass', hidden=True)
        self.net.add_network('Corp', security='WPA2 802.1X')
        self.assertTrue(self.join('Open')['ok'])
        self.assertEqual(self.join('Secret', 'secret-pass')['reason'], 'not_found')
        self.assertTrue(self.join('Secret', 'secret-pass', hidden=True)['ok'])
        self.assertEqual(self.join('Corp', 'some-password')['reason'], 'unsupported')
        self.assertEqual(self.join('Office')['reason'], 'password_needed')

    def test_no_internet_is_a_success_with_a_warning(self):
        self.net.add_network('Cafe', internet=False)
        result = self.join('Cafe')
        self.assertEqual((result['ok'], result['reason']), (True, 'no_internet'))

    def test_special_characters(self):
        self.net.add_network(TRICKY_SSID, TRICKY_PASSWORD)
        self.wifi.open_hotspot()
        self.assertIn(TRICKY_SSID, [n['ssid'] for n in self.wifi.networks()])
        self.assertTrue(self.join(TRICKY_SSID, TRICKY_PASSWORD)['ok'])
        self.assertEqual(self.wifi.status()['ssid'], TRICKY_SSID)

    def test_password_is_never_in_a_command_or_a_log(self):
        with self.assertLogs(level='INFO') as logs:
            self.join('Office', 'office-pass')
            self.join('Office', 'wrong-pass')
        for text in [*self.net.commands, *logs.output, str(self.wifi.status())]:
            self.assertNotIn('office-pass', text)
            self.assertNotIn('wrong-pass', text)

    def test_unexpected_error_still_restores_the_hotspot(self):
        self.wifi.open_hotspot()

        def crash(*args):
            raise RuntimeError('boom')

        self.wifi._activate = crash
        with self.assertLogs(level='ERROR'):
            result = self.join('Office', 'office-pass')
        self.assertEqual((result['reason'], result['now_on']), ('error', 'HighlightBot'))
        self.assertIsNone(self.wifi.status()['busy'])

    def test_invalid_input_is_rejected_before_touching_wifi(self):
        for ssid, password in (('', ''), ('x' * 33, ''), ('Office', 'short'),
                               ('Office', 'x' * 64), ('Off\nice', ''), ('Office', 'a\nbcdefgh')):
            with self.assertRaises(ValueError):
                self.wifi.join(ssid, password)
        self.assertEqual(self.net.commands, [])

    def test_old_result_is_gone_while_a_new_join_runs(self):
        self.join('Office', 'wrong-pass')
        seen = []
        activate = self.wifi._activate

        def look_then_activate(*args):
            seen.append(self.wifi.status()['last_join'])
            activate(*args)

        self.wifi._activate = look_then_activate
        self.join('Office', 'office-pass')
        self.assertEqual(seen, [None])

    def test_only_one_operation_at_a_time(self):
        self.wifi._begin('scanning')
        with self.assertRaises(WifiBusy):
            self.wifi.join('Office', 'office-pass')


class SavedNetworksTest(WifiTest):
    def test_list_marks_saved_networks_and_keeps_the_scan_on_the_hotspot(self):
        self.net.add_saved('Office', 'office-pass', name='preconfigured')
        self.net.add_saved('Home', 'home-pass')
        self.wifi.open_hotspot()
        listed = {n['ssid']: n for n in self.wifi.networks()}
        self.assertTrue(listed['Office']['saved'])
        self.assertEqual(listed['Office']['signal'], 80)
        self.assertIsNone(listed['Home']['signal'])
        self.assertNotIn('HighlightBot', listed)

    def test_forgetting_the_current_network_opens_the_hotspot(self):
        self.join('Office', 'office-pass')
        self.wifi.forget('Office')
        self.assertEqual(self.net.active, HOTSPOT_UUID)
        self.assertEqual(list(self.net.profiles), [HOTSPOT_UUID])

    def test_forget_does_not_touch_the_hotspot(self):
        self.wifi.open_hotspot()
        self.wifi.forget('HighlightBot')
        self.assertEqual(self.net.active, HOTSPOT_UUID)

    def test_scan_from_the_hotspot_comes_back_to_it(self):
        self.wifi.open_hotspot()
        self.net.add_network('New', 'new-password')
        self.wifi.request_scan()
        self.assertEqual(self.net.active, HOTSPOT_UUID)
        self.assertIn('New', [n['ssid'] for n in self.wifi.networks()])


class WatchTest(WifiTest):
    def setUp(self):
        super().setUp()
        self.join('Office', 'office-pass')
        self.office = self.net.air.pop('Office')

    def test_hotspot_opens_when_the_network_is_lost_and_closes_when_it_returns(self):
        self.watch_for(50)
        self.assertIsNone(self.net.active)
        self.watch_for(30)
        self.assertEqual(self.net.active, HOTSPOT_UUID)
        self.watch_for(320)
        self.assertEqual(self.net.active, HOTSPOT_UUID)
        self.net.air['Office'] = self.office
        self.watch_for(320)
        self.assertEqual(self.net.on, 'Office')

    def test_a_connected_phone_keeps_the_hotspot_open(self):
        self.watch_for(80)
        self.net.air['Office'] = self.office
        self.net.hotspot_clients = 'Station 02:00:00:00:05:00 (on wlan0)'
        self.watch_for(700)
        self.assertEqual(self.net.active, HOTSPOT_UUID)
        self.net.hotspot_clients = ''
        self.watch_for(320)
        self.assertEqual(self.net.on, 'Office')

    def test_a_requested_hotspot_stays_open(self):
        self.net.air['Office'] = self.office
        self.wifi.request_hotspot()
        self.watch_for(1000)
        self.assertEqual(self.net.active, HOTSPOT_UUID)

    def test_returns_to_a_saved_lan_without_internet(self):
        self.watch_for(80)
        self.net.air['Office'] = {**self.office, 'internet': False}
        self.watch_for(320)
        self.assertEqual(self.net.on, 'Office')

    def test_ethernet_makes_the_hotspot_unnecessary(self):
        self.net.ethernet = True
        self.watch_for(300)
        self.assertIsNone(self.net.active)

    def test_hotspot_is_retried(self):
        self.net.hotspot_failures = 4
        with self.assertLogs(level='ERROR'):
            self.watch_for(200)
        self.assertEqual(self.net.active, HOTSPOT_UUID)


class ParsingTest(unittest.TestCase):
    def test_split_terse(self):
        self.assertEqual(split_terse(r'Caf\: \\x:80:WPA2'), ['Caf: \\x', '80', 'WPA2'])


if __name__ == '__main__':
    unittest.main()
