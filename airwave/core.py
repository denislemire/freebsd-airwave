# SPDX-License-Identifier: BSD-2-Clause
"""FreeBSD supplicant protocol. No shell, command-line secrets or config rewrites."""
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import secrets
import tempfile
import time


class WifiError(Exception):
    pass


def decode_ssid(value):
    """Decode wpa's printf_encode form without interpreting arbitrary escapes."""
    out = bytearray()
    i = 0
    escapes = {'n': 10, 'r': 13, 't': 9, 'e': 27, '\\': 92, '"': 34}
    while i < len(value):
        if value[i] == '\\' and i + 1 < len(value):
            c = value[i + 1]
            if c == 'x' and re.fullmatch('[0-9a-fA-F]{2}', value[i+2:i+4]):
                out.append(int(value[i+2:i+4], 16))
                i += 4
                continue
            if c in escapes:
                out.append(escapes[c])
                i += 2
                continue
        out.extend(value[i].encode('utf-8'))
        i += 1
    return bytes(out)


def security(flags):
    # Refuse unsupported security rather than silently weakening it.
    if 'EAP' in flags or 'OWE' in flags or 'WEP' in flags:
        return 'unsupported'
    if 'WPA2-PSK' in flags or 'RSN-PSK' in flags:
        return 'wpa2'
    if 'WPA' in flags or 'RSN' in flags or 'SAE' in flags:
        return 'unsupported'
    tokens = re.findall(r'\[([^]]+)\]', flags)
    return 'open' if ('ESS' in tokens and set(tokens) <= {'ESS', 'WPS'} and
                      ''.join('[' + t + ']' for t in tokens) == flags) else 'unsupported'


def parse_scan(text):
    networks = {}
    for line in text.splitlines()[1:]:
        parts = line.split('\t', 4)
        if len(parts) != 5:
            continue
        bssid, frequency, signal, flags, encoded = parts
        ssid = decode_ssid(encoded)
        if not 1 <= len(ssid) <= 32:
            continue  # Hidden SSIDs require explicit provisioning, not guessing.
        try:
            frequency, signal = int(frequency), int(signal)
        except ValueError:
            continue
        kind = security(flags)
        key = (ssid.hex(), kind)
        item = {'ssid_hex': ssid.hex(), 'name': ssid.decode('utf-8', 'replace'),
                'security': kind, 'signal': max(0, min(100, 2 * (signal + 100))),
                'dbm': signal, 'frequency': frequency, 'saved': False,
                'connected': False}
        if key not in networks or signal > networks[key]['dbm']:
            networks[key] = item
    return list(networks.values())


class Control:
    def __init__(self, interface, directory='/var/run/wpa_supplicant'):
        if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,14}', interface):
            raise WifiError('Invalid wireless interface')
        self.interface = interface
        self.directory = directory

    def request(self, command):
        if '\n' in command or '\r' in command or '\0' in command:
            raise WifiError('Invalid supplicant command')
        # mkdtemp is private; other local users cannot inject replies or see PSKs.
        with tempfile.TemporaryDirectory(prefix='airwave-') as tmp:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
                sock.settimeout(3)
                sock.bind(str(Path(tmp) / 'ctl'))
                sock.connect(str(Path(self.directory) / self.interface))
                sock.send(command.encode('ascii'))
                data, _, flags, _ = sock.recvmsg(262144)
                if flags & socket.MSG_TRUNC:
                    raise WifiError('Supplicant response too large')
                result = data.decode('utf-8', 'replace').rstrip('\n')
                if result.startswith(('FAIL', 'UNKNOWN COMMAND')):
                    raise WifiError('The wireless service rejected the request')
                return result

    def ok(self, command):
        if self.request(command) != 'OK':
            raise WifiError('Unexpected wireless service response')

    def status(self):
        return dict(line.split('=', 1) for line in self.request('STATUS').splitlines()
                    if '=' in line)

    def profiles(self):
        out = []
        for line in self.request('LIST_NETWORKS').splitlines()[1:]:
            fields = line.split('\t')
            if len(fields) == 4 and fields[0].isdigit():
                out.append((fields[0], decode_ssid(fields[1]), fields[3]))
        return out

    def snapshot(self, scan=False):
        if scan:
            self.ok('SCAN')
            time.sleep(3)  # Cached results can remain; do not claim scan completion.
        status = self.status()
        profiles = self.profiles()
        saved = set()
        for number, name, _ in profiles:
            try:
                key_mgmt = self.request(f'GET_NETWORK {number} key_mgmt')
                if key_mgmt == 'NONE':
                    kind = 'open'
                elif ('WPA-PSK' in key_mgmt.split() and
                      'RSN' in self.request(f'GET_NETWORK {number} proto').split()):
                    kind = 'wpa2'
                else:
                    kind = 'unsupported'
                saved.add((name.hex(), kind))
            except WifiError:
                pass  # An incomplete profile must not bypass a password/open-network dialog.
        current = decode_ssid(status.get('ssid', '')).hex()
        key = status.get('key_mgmt', '')
        current_security = 'wpa2' if 'PSK' in key else 'open' if key == 'NONE' else 'unsupported'
        networks = parse_scan(self.request('SCAN_RESULTS'))
        for item in networks:
            item['connected'] = (item['ssid_hex'] == current and
                                 item['security'] == current_security and
                                 status.get('wpa_state') == 'COMPLETED')
            item['saved'] = (item['ssid_hex'], item['security']) in saved
        networks.sort(key=lambda n: (not n['connected'], not n['saved'], -n['signal'], n['name']))
        return {'interface': self.interface, 'state': status.get('wpa_state', 'UNKNOWN'),
                'ssid': decode_ssid(status.get('ssid', '')).decode('utf-8', 'replace'),
                'networks': networks, 'scan_requested': scan}


class Manager:
    def __init__(self, control, store='/var/db/airwave/networks.json',
                 renew=None, wait=45, sleep=time.sleep, clock=time.monotonic):
        self.control, self.store, self.renew = control, Path(store), renew
        self.wait, self.sleep, self.clock = wait, sleep, clock

    def load(self):
        if not self.store.exists():
            return {}
        return json.loads(self.store.read_text())

    def save(self, profiles):
        self.store.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix='.networks-', dir=self.store.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(profiles, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.store)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def add(self, ssid_hex, kind, psk, marker):
        if not re.fullmatch(r'airwave_[a-f0-9]{32}', marker):
            raise WifiError('Invalid saved profile marker')
        number = self.control.request('ADD_NETWORK')
        if not number.isdigit():
            raise WifiError('Invalid network identifier')
        try:
            self.control.ok(f'SET_NETWORK {number} ssid {ssid_hex}')
            self.control.ok(f'SET_NETWORK {number} id_str \"{marker}\"')
            self.control.ok(f'SET_NETWORK {number} priority 10')
            if kind == 'wpa2':
                self.control.ok(f'SET_NETWORK {number} key_mgmt WPA-PSK')
                self.control.ok(f'SET_NETWORK {number} proto RSN')
                self.control.ok(f'SET_NETWORK {number} psk {psk}')
            elif kind == 'open':
                self.control.ok(f'SET_NETWORK {number} key_mgmt NONE')
            else:
                raise WifiError('This network security type is not supported yet')
        except Exception:
            self.control.ok(f'REMOVE_NETWORK {number}')
            raise
        return number

    def restore_profiles(self):
        existing = set()
        for number, _, _ in self.control.profiles():
            try:
                existing.add(self.control.request(f'GET_NETWORK {number} id_str').strip('"'))
            except WifiError:
                pass  # Administrator profiles need not have id_str.
        for ssid_hex, item in self.load().items():
            validate_ssid(ssid_hex)
            marker = item['marker']
            if marker not in existing:
                kind, psk = item['security'], item['psk']
                if kind == 'wpa2' and not re.fullmatch('[a-f0-9]{64}', psk):
                    raise WifiError('Invalid saved profile')
                number = self.add(ssid_hex, kind, psk, marker)
                self.control.ok(f'ENABLE_NETWORK {number}')

    def connect(self, ssid_hex, kind, password, remember):
        ssid = validate_ssid(ssid_hex)
        visible = self.control.snapshot()['networks']
        if not any(n['ssid_hex'] == ssid_hex and n['security'] == kind for n in visible):
            raise WifiError('Network is no longer available. Refresh and try again.')
        if kind not in ('wpa2', 'open'):
            raise WifiError('Enterprise, WEP, OWE and WPA3-only networks are not supported yet')
        before = self.control.profiles()
        previous = next((number for number, _, flags in before if '[CURRENT]' in flags), None)
        enabled = [number for number, _, flags in before if '[DISABLED]' not in flags]
        existing = None
        for candidate, name, _ in before:
            if name != ssid:
                continue
            key_mgmt = self.control.request(f'GET_NETWORK {candidate} key_mgmt')
            proto = self.control.request(f'GET_NETWORK {candidate} proto') if kind == 'wpa2' else ''
            if ((kind == 'open' and key_mgmt == 'NONE') or
                    (kind == 'wpa2' and 'WPA-PSK' in key_mgmt.split() and 'RSN' in proto.split())):
                existing = candidate
                break
        created = None
        psk = ''
        marker = 'airwave_' + secrets.token_hex(16)
        if password:
            if kind != 'wpa2' or not 8 <= len(password) <= 63 or not password.isascii():
                raise WifiError('WPA2 passwords must contain 8–63 ASCII characters')
            psk = hashlib.pbkdf2_hmac('sha1', password.encode(), ssid, 4096, 32).hex()
        elif kind == 'wpa2' and existing is None:
            raise WifiError('Enter the network password')
        try:
            if existing is not None and not password:
                number = existing
            else:
                number = created = self.add(ssid_hex, kind, psk, marker)
            self.control.ok(f'SELECT_NETWORK {number}')
            deadline = self.clock() + self.wait
            while self.clock() < deadline:
                status = self.control.status()
                if status.get('wpa_state') == 'COMPLETED' and status.get('id') == number:
                    if self.renew:
                        self.renew(self.control.interface)
                    # Restore other networks' prior enablement after SELECT_NETWORK.
                    for old in enabled:
                        if old != number:
                            self.control.ok(f'ENABLE_NETWORK {old}')
                    if created and remember:
                        saved = self.load()
                        saved[ssid_hex] = {'security': kind, 'psk': psk, 'marker': marker}
                        self.save(saved)
                    return {'connected': True, 'remembered': bool(created and remember),
                            'message': 'Connected. IP connectivity is not independently tested.'}
                self.sleep(1)
            raise WifiError('Connection timed out. The previous network was requested again.')
        except Exception:
            # This runs even if a UI disappears: transaction belongs to the service.
            if created:
                self.control.ok(f'REMOVE_NETWORK {created}')
            if previous is not None:
                self.control.ok(f'SELECT_NETWORK {previous}')
            for old in enabled:
                self.control.ok(f'ENABLE_NETWORK {old}')
            for old, _, flags in before:
                if '[DISABLED]' in flags:
                    self.control.ok(f'DISABLE_NETWORK {old}')
            if self.renew and previous is not None:
                # Request DHCP again on the restored link; association may still be pending.
                try:
                    self.renew(self.control.interface)
                except Exception:
                    pass  # Recovery is best-effort, never a connectivity guarantee.
            raise


def validate_ssid(value):
    if not re.fullmatch(r'(?:[0-9a-f]{2}){1,32}', value):
        raise WifiError('Invalid network name')
    return bytes.fromhex(value)
