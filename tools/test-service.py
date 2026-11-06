# SPDX-License-Identifier: BSD-2-Clause
"""Real private D-Bus, original-sender Polkit boundary; no host/network mutations."""
import json
import os
import time
import unittest
from gi.repository import Gio, GLib
from airwave.service import Service, BUS, PATH

AUTH_XML = '''<node><interface name="org.freedesktop.PolicyKit1.Authority">
<method name="CheckAuthorization"><arg type="(sa{sv})" direction="in"/>
<arg type="s" direction="in"/><arg type="a{ss}" direction="in"/>
<arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="(bba{ss})" direction="out"/></method></interface></node>'''


def connection():
    return Gio.DBusConnection.new_for_address_sync(os.environ['DBUS_SESSION_BUS_ADDRESS'],
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
        None, None)


def own(conn, name):
    reply = conn.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
        'org.freedesktop.DBus', 'RequestName', GLib.Variant('(su)', (name, 0)),
        GLib.VariantType.new('(u)'), Gio.DBusCallFlags.NONE, 3000, None)
    assert reply.unpack()[0] == 1


class FakeManager:
    def __init__(self):
        self.calls = []
        self.control = self
        self.delay = 0

    def restore_profiles(self):
        self.calls.append('restore')

    def snapshot(self, scan):
        time.sleep(self.delay)
        self.calls.append(('snapshot', scan))
        return {'state': 'COMPLETED', 'ssid': 'Synthetic', 'networks': []}

    def connect(self, *params):
        self.calls.append(('connect', params))
        return {'connected': True}


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = connection()
        cls.client = connection()
        own(cls.server, BUS)
        own(cls.server, 'org.freedesktop.PolicyKit1')
        cls.allow = True
        cls.subjects = []
        def authorization(conn, sender, path, iface, method, args, invocation):
            subject, action, details, flags, cancel = args.unpack()
            cls.subjects.append((subject, action))
            invocation.return_value(GLib.Variant('((bba{ss}))', ((cls.allow, False, {}),)))
        cls.reg = cls.server.register_object('/org/freedesktop/PolicyKit1/Authority',
            Gio.DBusNodeInfo.new_for_xml(AUTH_XML).interfaces[0], authorization, None, None)
        cls.service = Service(cls.server)

    def setUp(self):
        type(self).allow = True
        self.service.manager = FakeManager()
        self.service.restored = False

    def call(self, method, params):
        result = []
        loop = GLib.MainLoop()
        def done(conn, reply, _):
            try:
                result.append(json.loads(conn.call_finish(reply).unpack()[0]))
            except GLib.Error as error:
                result.append(error)
            loop.quit()
        self.client.call(BUS, PATH, BUS, method, params, GLib.VariantType.new('(s)'),
            Gio.DBusCallFlags.NONE, 4000, None, done, None)
        timer = GLib.timeout_add(5000, lambda: (loop.quit(), False)[1])
        loop.run()
        GLib.source_remove(timer)
        self.assertTrue(result, 'D-Bus call did not complete')
        return result[0]

    def test_original_sender_authorized_before_any_work(self):
        result = self.call('Snapshot', GLib.Variant('(b)', (False,)))
        self.assertEqual(result['ssid'], 'Synthetic')
        subject, action = self.subjects[-1]
        self.assertEqual(subject[0], 'system-bus-name')
        self.assertEqual(subject[1]['name'], self.client.get_unique_name())
        self.assertEqual(action, 'org.freebsd.airwave.read')
        self.assertEqual(self.service.manager.calls, ['restore', ('snapshot', False)])

    def test_denied_caller_cannot_read_or_mutate(self):
        type(self).allow = False
        result = self.call('Connect', GLib.Variant('(sssb)', ('6162', 'wpa2', 'secret123', True)))
        self.assertIsInstance(result, GLib.Error)
        self.assertIn('NotAuthorized', result.message)
        self.assertEqual(self.service.manager.calls, [])
        self.assertFalse(self.service.busy)

    def test_connect_uses_separate_permission_and_typed_arguments(self):
        result = self.call('Connect', GLib.Variant('(sssb)', ('6162', 'wpa2', 'secret123', False)))
        self.assertTrue(result['connected'])
        self.assertEqual(self.subjects[-1][1], 'org.freebsd.airwave.connect')
        self.assertEqual(self.service.manager.calls[-1], ('connect', ('6162', 'wpa2', 'secret123', False)))

    def test_busy_rejects_instead_of_queueing_secrets(self):
        self.service.busy = True
        try:
            result = self.call('Snapshot', GLib.Variant('(b)', (False,)))
            self.assertIsInstance(result, GLib.Error)
            self.assertIn('.Busy', result.message)
            self.assertEqual(self.service.manager.calls, [])
        finally:
            self.service.busy = False

    def test_wrong_signature_rejected_by_bus(self):
        result = self.call('Connect', GLib.Variant('(s)', ('bad input',)))
        self.assertIsInstance(result, GLib.Error)
        self.assertEqual(self.service.manager.calls, [])

    @classmethod
    def tearDownClass(cls):
        cls.service.pool.shutdown()
        cls.client.close_sync(None)
        cls.server.close_sync(None)


if __name__ == '__main__':
    unittest.main()
