# SPDX-License-Identifier: BSD-2-Clause
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from airwave.core import Control, Manager, WifiError, decode_ssid, parse_scan, security, validate_ssid

SSID = b'Coffee & Code'
HEX = SSID.hex()
SCAN = 'bssid / frequency / signal level / flags / ssid\n02:00:00:00:00:01\t5180\t-48\t[WPA2-PSK-CCMP][ESS]\tCoffee & Code\n'


class FakeControl:
    interface = 'wlan0'

    def __init__(self, success=True, existing=False):
        self.commands = []
        self.success = success
        self.existing = existing
        self.fail = None

    def request(self, command):
        self.commands.append(command)
        if self.fail and command.startswith(self.fail):
            raise WifiError('Injected failure')
        if command == 'ADD_NETWORK':
            return '7'
        if command.startswith('GET_NETWORK'):
            return 'WPA-PSK' if command.endswith('key_mgmt') else 'RSN'
        return 'OK'

    def ok(self, command):
        self.request(command)

    def snapshot(self):
        return {'networks': parse_scan(SCAN)}

    def profiles(self):
        return [('1', b'Previous', '[CURRENT]'), ('2', b'Disabled', '[DISABLED]')] + (
            [('3', SSID, '')] if self.existing else [])

    def status(self):
        return {'wpa_state': 'COMPLETED' if self.success else 'SCANNING',
                'id': '3' if self.existing else '7'}


class CoreTests(unittest.TestCase):
    def test_ssid_round_trip_and_no_escape_injection(self):
        self.assertEqual(decode_ssid(r'a\x00b\t\\\"'), b'a\x00b\t\\"')
        for value in ['', 'ab\nSCAN', '00' * 33, 'zz', '-1', 'F0']:
            with self.assertRaises(WifiError):
                validate_ssid(value)
        self.assertEqual(validate_ssid('00ff'), b'\0\xff')

    def test_security_refuses_downgrades(self):
        for flags in ['[WPA-PSK-TKIP][ESS]', '[WPA2-EAP-CCMP][ESS]', '[WEP][ESS]',
                      '[RSN-SAE-CCMP][ESS]', '[OWE][ESS]', '[UNKNOWN][ESS]']:
            self.assertEqual(security(flags), 'unsupported')
        self.assertEqual(security('[ESS]'), 'open')
        self.assertEqual(security('[WPS][ESS]'), 'open')
        self.assertEqual(security('[IBSS]'), 'unsupported')
        self.assertEqual(security('[WPA2-PSK+SAE-CCMP][ESS]'), 'wpa2')

    def test_deduplicate_only_same_security_choose_strongest(self):
        text = SCAN + SCAN.splitlines()[1].replace('-48', '-70') + '\n'
        text += '02:00:00:00:00:02\t2412\t-60\t[ESS]\tCoffee & Code\n'
        items = parse_scan(text)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]['dbm'], -48)
        self.assertEqual(items[0]['signal'], 100)

    def test_malformed_and_hidden_results(self):
        self.assertEqual(parse_scan('header\nbad\na\tbad\t-50\t[ESS]\tx\n'
                                        'a\t2412\t-50\t[ESS]\t\n'), [])

    def test_success_derives_psk_and_private_atomic_store(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory) / 'profiles.json'
            control = FakeControl()
            result = Manager(control, store=store).connect(HEX, 'wpa2', 'correct horse', True)
            self.assertTrue(result['connected'])
            self.assertEqual(store.stat().st_mode & 0o777, 0o600)
            self.assertNotIn('correct horse', store.read_text())
            self.assertEqual(len(json.loads(store.read_text())[HEX]['psk']), 64)
            self.assertIn('ENABLE_NETWORK 1', control.commands)
            self.assertNotIn('ENABLE_NETWORK 2', control.commands)
            self.assertFalse(any('SAVE_CONFIG' in c for c in control.commands))

    def test_timeout_rolls_back_without_persisting(self):
        with tempfile.TemporaryDirectory() as directory:
            control = FakeControl(success=False)
            store = Path(directory) / 'profiles.json'
            manager = Manager(control, store=store, wait=0)
            with self.assertRaisesRegex(WifiError, 'timed out'):
                manager.connect(HEX, 'wpa2', 'correct horse', True)
            self.assertIn('REMOVE_NETWORK 7', control.commands)
            self.assertIn('SELECT_NETWORK 1', control.commands)
            self.assertIn('DISABLE_NETWORK 2', control.commands)
            self.assertNotIn('ENABLE_NETWORK 2', control.commands)
            self.assertFalse(store.exists())

    def test_dhcp_failure_rolls_back(self):
        control = FakeControl()
        def failed(_):
            raise WifiError('DHCP failed')
        with self.assertRaisesRegex(WifiError, 'DHCP'):
            Manager(control, renew=failed).connect(HEX, 'wpa2', 'correct horse', False)
        self.assertIn('REMOVE_NETWORK 7', control.commands)
        self.assertIn('SELECT_NETWORK 1', control.commands)

    def test_setup_failure_cleans_partial_profile(self):
        control = FakeControl()
        control.fail = 'SET_NETWORK 7 psk'
        with self.assertRaises(WifiError):
            Manager(control).connect(HEX, 'wpa2', 'correct horse', False)
        self.assertIn('REMOVE_NETWORK 7', control.commands)
        self.assertIn('SELECT_NETWORK 1', control.commands)

    def test_saved_selection_never_reads_or_rewrites_secret(self):
        control = FakeControl(existing=True)
        self.assertTrue(Manager(control).connect(HEX, 'wpa2', '', False)['connected'])
        self.assertIn('SELECT_NETWORK 3', control.commands)
        self.assertNotIn('ADD_NETWORK', control.commands)
        self.assertFalse(any(c.endswith(' psk') for c in control.commands))

    def test_saved_open_profile_cannot_satisfy_wpa2_request(self):
        control = FakeControl(existing=True)
        original = control.request
        control.request = lambda c: 'NONE' if c.endswith('key_mgmt') else original(c)
        with self.assertRaisesRegex(WifiError, 'password'):
            Manager(control).connect(HEX, 'wpa2', '', False)
        self.assertNotIn('SELECT_NETWORK 3', control.commands)

    def test_password_and_ssid_injection_rejected_before_mutation(self):
        for password in ['short', 'x' * 64, 'bad\N{SNOWMAN}password']:
            control = FakeControl()
            with self.assertRaises(WifiError):
                Manager(control).connect(HEX, 'wpa2', password, False)
            self.assertNotIn('ADD_NETWORK', control.commands)

    def test_real_unix_datagram_and_private_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            sock.bind(str(Path(directory) / 'wlan0'))
            errors = []
            def serve():
                try:
                    request, address = sock.recvfrom(4096)
                    self.assertEqual(request, b'PING')
                    self.assertEqual(Path(address).parent.stat().st_mode & 0o777, 0o700)
                    sock.sendto(b'PONG\n', address)
                except Exception as error:
                    errors.append(error)
            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            self.assertEqual(Control('wlan0', directory).request('PING'), 'PONG')
            thread.join(3)
            sock.close()
            self.assertFalse(errors)

    def test_remembered_password_survives_legacy_profile_with_same_ssid(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory) / 'profiles.json'
            control = FakeControl(existing=True)
            manager = Manager(control, store=store)
            marker = 'airwave_' + 'a' * 32
            manager.save({HEX: {'security': 'wpa2', 'psk': 'b' * 64, 'marker': marker}})
            manager.restore_profiles()
            self.assertIn('ADD_NETWORK', control.commands)
            self.assertIn('SET_NETWORK 7 id_str "' + marker + '"', control.commands)
            self.assertIn('ENABLE_NETWORK 7', control.commands)
            # A later service restart reuses its exact owned marker, not legacy SSID identity.
            control.commands.clear()
            original = control.request
            control.request = lambda c: '"' + marker + '"' if c.endswith('id_str') else original(c)
            manager.restore_profiles()
            self.assertNotIn('ADD_NETWORK', control.commands)

    def test_connected_row_does_not_confuse_open_and_secured_names(self):
        class SnapshotControl(Control):
            def status(self):
                return {'ssid': 'Coffee & Code', 'key_mgmt': 'WPA2-PSK', 'wpa_state': 'COMPLETED'}
            def profiles(self):
                return [('3', SSID, '[CURRENT]')]
            def request(self, command):
                if command.endswith('key_mgmt'):
                    return 'WPA-PSK'
                if command.endswith('proto'):
                    return 'RSN'
                return SCAN + '02:00:00:00:00:02\t2412\t-60\t[ESS]\tCoffee & Code\n'
        networks = SnapshotControl('wlan0').snapshot()['networks']
        self.assertEqual([n['security'] for n in networks if n['connected']], ['wpa2'])
        self.assertEqual([n['security'] for n in networks if n['saved']], ['wpa2'])

    def test_interface_and_command_injection(self):
        for interface in ['../wlan0', 'wlan0;id', '', 'x'*16]:
            with self.assertRaises(WifiError):
                Control(interface)
        with self.assertRaises(WifiError):
            Control('wlan0').request('PING\nTERMINATE')


if __name__ == '__main__':
    unittest.main()
