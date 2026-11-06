# SPDX-License-Identifier: BSD-2-Clause
"""System D-Bus endpoint; Polkit sees the original unique bus sender."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
from pathlib import Path
import gi
from gi.repository import Gio, GLib
from .core import Control, Manager, WifiError

BUS = 'org.freebsd.Airwave1'
PATH = '/org/freebsd/Airwave1'
XML = '''<node><interface name="org.freebsd.Airwave1">
<method name="Snapshot"><arg name="scan" type="b" direction="in"/>
<arg name="result" type="s" direction="out"/></method>
<method name="Connect"><arg name="ssid" type="s" direction="in"/>
<arg name="security" type="s" direction="in"/><arg name="password" type="s" direction="in"/>
<arg name="remember" type="b" direction="in"/><arg name="result" type="s" direction="out"/></method>
</interface></node>'''


def renew(interface):
    # rc's per-interface startup uses the host's existing IPv4/IPv6 configuration.
    result = subprocess.run(['/usr/sbin/service', 'dhclient', 'restart', interface],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=20, check=False)
    if result.returncode:
        raise WifiError('Address renewal failed; the previous network was requested again')


class Service:
    def __init__(self, connection, interface='wlan0'):
        self.connection = connection
        self.manager = Manager(Control(interface), renew=renew)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.restored = False
        self.registration = connection.register_object(
            PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], self.call, None, None)

    def call(self, connection, sender, path, interface, method, params, invocation):
        if self.busy:
            invocation.return_dbus_error(BUS + '.Busy', 'A wireless operation is in progress')
            return
        if method not in ('Snapshot', 'Connect'):
            invocation.return_dbus_error(BUS + '.Unsupported', 'Unsupported operation')
            return
        self.busy = True
        action = 'org.freebsd.airwave.' + ('connect' if method == 'Connect' else 'read')
        # Never trust a PID/UID supplied by the client. Polkit resolves system-bus-name.
        subject = ('system-bus-name', {'name': GLib.Variant('s', sender)})
        args = GLib.Variant('((sa{sv})sa{ss}us)', (subject, action, {}, 1, ''))
        connection.call('org.freedesktop.PolicyKit1', '/org/freedesktop/PolicyKit1/Authority',
                        'org.freedesktop.PolicyKit1.Authority', 'CheckAuthorization', args,
                        GLib.VariantType.new('((bba{ss}))'), Gio.DBusCallFlags.NONE,
                        120000, None, self.authorized, (method, params.unpack(), invocation))

    def authorized(self, connection, result, context):
        method, params, invocation = context
        try:
            decision = connection.call_finish(result).unpack()[0]
            if not decision[0]:
                raise WifiError('Only the active local desktop session may manage Wi-Fi')
        except Exception:
            self.busy = False
            invocation.return_dbus_error(BUS + '.NotAuthorized', 'Wi-Fi access was not authorized')
            return
        future = self.pool.submit(self.work, method, params)
        future.add_done_callback(lambda completed: GLib.idle_add(self.finish, completed, invocation))

    def work(self, method, params):
        if not self.restored:
            self.manager.restore_profiles()
            self.restored = True
        if method == 'Snapshot':
            return self.manager.control.snapshot(params[0])
        return self.manager.connect(*params)

    def finish(self, future, invocation):
        self.busy = False
        try:
            invocation.return_value(GLib.Variant('(s)', (json.dumps(future.result()),)))
        except WifiError as error:
            invocation.return_dbus_error(BUS + '.Failed', str(error))
        except Exception:
            # Supplicant/OS exceptions can contain identifying paths; no raw payload logs.
            invocation.return_dbus_error(BUS + '.Unavailable',
                'Wireless service unavailable. Check wlan0 and wpa_supplicant setup.')
        return GLib.SOURCE_REMOVE


def main():
    if os.getuid() != 0:
        raise SystemExit('airwaved must run as root on the system bus')
    interface = os.environ.get('AIRWAVE_INTERFACE', 'wlan0')
    connection = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    service = Service(connection, interface)
    owner = Gio.bus_own_name_on_connection(connection, BUS, Gio.BusNameOwnerFlags.NONE,
                                         None, lambda *args: loop.quit())
    loop = GLib.MainLoop()
    loop.run()


if __name__ == '__main__':
    main()
