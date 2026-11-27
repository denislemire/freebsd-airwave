# SPDX-License-Identifier: BSD-2-Clause
"""Run the native daemon on a private bus with a synthetic datagram supplicant."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import tempfile
import threading
import time
from gi.repository import GLib, Gio

BUS = 'org.freebsd.Airwave1'
PATH = '/org/freebsd/Airwave1'
AUTH = 'org.freedesktop.PolicyKit1'
AUTH_XML = """<node><interface name="org.freedesktop.PolicyKit1.Authority">
<method name="CheckAuthorization"><arg type="(sa{sv})" direction="in"/>
<arg type="s" direction="in"/><arg type="a{ss}" direction="in"/>
<arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="(bba{ss})" direction="out"/></method></interface></node>"""
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
def daemon_call(method, params):
    return bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
                         'org.freedesktop.DBus', method, params, None, 0, 2000, None)
assert daemon_call('RequestName', GLib.Variant('(su)', (AUTH, 0))).unpack()[0] == 1
allow = True
actions = []
def authorize(conn, sender, path, iface, method, args, invocation):
    subject, action, *_ = args.unpack()
    assert subject == ('system-bus-name', {'name': bus.get_unique_name()})
    actions.append(action)
    invocation.return_value(GLib.Variant('((bba{ss}))', ((allow, False, {}),)))
bus.register_object('/org/freedesktop/PolicyKit1/Authority',
                    Gio.DBusNodeInfo.new_for_xml(AUTH_XML).interfaces[0], authorize, None, None)

def call(method, params):
    loop = GLib.MainLoop()
    result = []
    def finish(conn, reply, _):
        try:
            result.append(json.loads(conn.call_finish(reply).unpack()[0]))
        except GLib.Error as exc:
            result.append(exc)
        finally:
            loop.quit()
    bus.call(BUS, PATH, BUS, method, params, GLib.VariantType.new('(s)'), 0, 5000, None, finish, None)
    loop.run()
    return result[0]

encoded = r'<b>&%s$()\n\x00\xff'
raw = b'<b>&%s$()\n\x00\xff'
snap = GLib.Variant('(b)', (False,))
def join(hexname, kind='wpa2', password='synthetic-key'):
    return call('Connect', GLib.Variant('(sssb)', (hexname, kind, password, True)))

with tempfile.TemporaryDirectory(prefix='airwave-test-') as tmp:
    tmp = Path(tmp)
    daemon = tmp/'airwaved'
    store = tmp/'networks.json'
    flags = subprocess.check_output(['pkg-config','--cflags','--libs','gio-2.0','json-c'], text=True)
    subprocess.run(['cc','-g','-Wall',f'-DSOCKET_DIR="{tmp}"',f'-DPROFILE_STORE="{store}"',
                    'src/backend.c','src/service.c','-o',str(daemon),*shlex.split(flags),'-lcrypto'], check=True)
    sock = socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
    sock.bind(str(tmp/'wlan0'))
    sock.settimeout(.2)
    stop = threading.Event()
    commands = []
    errors = []
    reject_select = False
    def serve():
        while not stop.is_set():
            try:
                data, peer = sock.recvfrom(4096)
            except TimeoutError:
                continue
            try:
                assert Path(peer).parent.stat().st_mode & 0o777 == 0o700
                cmd = data.decode('ascii')
                commands.append(cmd)
                if cmd == 'STATUS':
                    reply = 'wpa_state=COMPLETED\nid=7\nkey_mgmt=WPA2-PSK\nssid=' + encoded
                elif cmd == 'LIST_NETWORKS':
                    reply = 'header\n1\tOld\tany\t[CURRENT]\n2\tDisabled\tany\t[DISABLED]'
                elif cmd.startswith('GET_NETWORK'):
                    reply = 'NONE' if cmd.endswith('key_mgmt') else 'FAIL'
                elif cmd == 'SCAN_RESULTS':
                    reply = ('header\na\t5180\t-48\t[WPA2-PSK-CCMP][ESS]\t' + encoded +
                             '\nb\t2412\t-60\t[ESS]\t' + encoded +
                             '\nc\t2412\t-80\t[WEP][ESS]\tOld')
                elif cmd == 'ADD_NETWORK':
                    reply = '7'
                elif cmd.startswith(('SET_NETWORK ', 'SELECT_NETWORK ', 'ENABLE_NETWORK ',
                                     'DISABLE_NETWORK ', 'REMOVE_NETWORK ')):
                    reply = 'FAIL' if reject_select and cmd == 'SELECT_NETWORK 7' else 'OK'
                else:
                    raise AssertionError('Unexpected supplicant operation')
                sock.sendto(reply.encode()+b'\n', peer)
            except BaseException as exc:
                errors.append(exc)
                break
    thread = threading.Thread(target=serve)
    thread.start()
    env = {**os.environ, 'DBUS_SYSTEM_BUS_ADDRESS': os.environ['DBUS_SESSION_BUS_ADDRESS'],
           'AIRWAVE_INTERFACE':'wlan0'}
    def start():
        child = subprocess.Popen([daemon],env=env)
        for _ in range(100):
            if daemon_call('NameHasOwner', GLib.Variant('(s)',(BUS,))).unpack()[0]:
                return child
            assert child.poll() is None, 'Daemon exited during startup'
            time.sleep(.02)
        child.terminate()
        child.wait()
        raise AssertionError('Daemon name acquisition timed out')
    child = None
    try:
        child = start()
        allow = False
        assert 'NotAuthorized' in str(call('Snapshot',snap)) and not commands
        allow = True
        view = call('Snapshot',snap)
        first = view['networks'][0]
        assert first['ssid_hex'] == raw.hex() and first['connected']
        assert first['name'].startswith('<b>&%s$()') and '\n' not in first['name']
        assert [n['security'] for n in view['networks']] == ["wpa2","open","unsupported"], view
        assert actions[-1] == 'org.freebsd.airwave.read'
        for name,kind,pw in [('aa\nSCAN','open',''), (raw.hex(),'unsupported',''),
                              (raw.hex(),'wpa2','short')]:
            assert isinstance(join(name,kind,pw), GLib.Error)
        assert 'ADD_NETWORK' not in commands
        reject_select = True
        assert isinstance(join(raw.hex()), GLib.Error)
        assert 'REMOVE_NETWORK 7' in commands and 'SELECT_NETWORK 1' in commands
        assert 'DISABLE_NETWORK 2' in commands and not store.exists()
        reject_select = False
        result = join(raw.hex())
        assert result['connected'] and result['remembered']
        assert actions[-1] == 'org.freebsd.airwave.connect'
        assert f'SET_NETWORK 7 ssid {raw.hex()}' in commands
        record = json.loads(store.read_text())[raw.hex()+'/wpa2']
        assert record['psk'] == hashlib.pbkdf2_hmac('sha1',b'synthetic-key',raw,4096,32).hex()
        assert store.stat().st_mode & 0o777 == 0o600
        assert 'synthetic-key' not in store.read_text()
        assert not any('synthetic-key' in cmd or cmd == 'SAVE_CONFIG' for cmd in commands)
        child.terminate()
        child.wait()
        commands.clear()
        child = start()
        assert isinstance(call('Snapshot',snap),dict)
        assert 'ENABLE_NETWORK 7' in commands
    finally:
        if child and child.poll() is None:
            child.terminate()
            child.wait()
        stop.set()
        thread.join()
        sock.close()
    assert not errors, errors
print('Native private-bus authorization, byte identity, association, rollback and private persistence passed.')
