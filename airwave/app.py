# SPDX-License-Identifier: BSD-2-Clause
"""Small native GTK4/libadwaita network browser and secret entry surface."""
import json
import sys
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib, Gtk

BUS = 'org.freebsd.Airwave1'
PATH = '/org/freebsd/Airwave1'


class Airwave(Adw.Application):
    def __init__(self):
        super().__init__(application_id='org.freebsd.Airwave',
                         flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.pending = False
        self.target = sys.argv[1] if len(sys.argv) == 2 else None
        self.connect('activate', self.activate)

    def activate(self, app):
        self.window = Adw.ApplicationWindow(application=self, title='Airwave',
                                            default_width=440, default_height=560)
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.refresh = Gtk.Button(icon_name='view-refresh-symbolic', tooltip_text='Refresh networks')
        self.refresh.connect('clicked', lambda *_: self.load(True))
        header.pack_end(self.refresh)
        toolbar.add_top_bar(header)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                      margin_start=24, margin_end=24, margin_top=18, margin_bottom=24)
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        hero.append(Gtk.Image(icon_name='network-wireless-symbolic', pixel_size=48))
        title = Gtk.Label(label='Wi-Fi')
        title.add_css_class('title-1')
        hero.append(title)
        subtitle = Gtk.Label(label='Find your next connection')
        subtitle.add_css_class('dim-label')
        hero.append(subtitle)
        box.append(hero)
        self.message = Gtk.Label(label='Finding nearby networks…', wrap=True, xalign=0)
        box.append(self.message)
        self.spinner = Gtk.Spinner(visible=False)
        box.append(self.spinner)
        self.group = Adw.PreferencesGroup(title='Nearby networks',
                                         description='Your current connection appears first')
        box.append(self.group)
        self.rows = []
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(box)
        toolbar.set_content(scroller)
        self.window.set_content(toolbar)
        self.window.present()
        self.load(False)

    def request(self, method, params, callback):
        if self.pending:
            return
        self.pending = True
        self.refresh.set_sensitive(False)
        self.group.set_sensitive(False)
        self.spinner.set_visible(True)
        self.spinner.start()
        # Connection and method calls are asynchronous: never freeze the desktop.
        def connected(source, result):
            try:
                connection = Gio.bus_get_finish(result)
                connection.call(BUS, PATH, BUS, method, params,
                                GLib.VariantType.new('(s)'), Gio.DBusCallFlags.NONE,
                                180000, None, done, None)
            except GLib.Error as error:
                failed(error)

        def failed(error):
            self.ready()
            if isinstance(error, GLib.Error):
                Gio.DBusError.strip_remote_error(error)
                detail = error.message
            else:
                detail = 'The wireless service returned an invalid reply.'
            self.message.set_text('Wi-Fi could not complete the request. ' + detail)

        def done(connection, result, data):
            try:
                value = json.loads(connection.call_finish(result).unpack()[0])
            except (GLib.Error, ValueError) as error:
                failed(error)
                return
            self.ready()
            callback(value)
        Gio.bus_get(Gio.BusType.SYSTEM, None, connected)

    def ready(self):
        self.pending = False
        self.refresh.set_sensitive(True)
        self.group.set_sensitive(True)
        self.spinner.stop()
        self.spinner.set_visible(False)

    def load(self, scan):
        self.request('Snapshot', GLib.Variant('(b)', (scan,)), self.render)

    def render(self, snapshot):
        for row in self.rows:
            self.group.remove(row)
        self.rows = []
        connected = snapshot['state'] == 'COMPLETED'
        self.message.set_text(('Connected to ' + snapshot['ssid']) if connected else 'Choose a network to connect')
        if snapshot.get('scan_requested'):
            self.message.set_text(self.message.get_text() + '\nShowing latest available scan results.')
        for network in snapshot['networks']:
            kind = network['security']
            row = Adw.ActionRow(title=GLib.markup_escape_text(network['name']))
            detail = 'Connected' if network['connected'] else ('Saved' if network['saved'] else {
                'wpa2': 'Password protected', 'open': 'Open · traffic is not encrypted',
                'unsupported': 'Security type not supported yet'}[kind])
            band = '6 GHz' if network['frequency'] >= 5925 else ('5 GHz' if network['frequency'] >= 4900 else '2.4 GHz')
            row.set_subtitle(f'{detail} · {band}')
            row.add_prefix(Gtk.Image(icon_name=signal_icon(network['signal'])))
            if network['connected']:
                row.add_suffix(Gtk.Image(icon_name='object-select-symbolic'))
            elif kind != 'open':
                row.add_suffix(Gtk.Image(icon_name='network-wireless-encrypted-symbolic'))
                if network['saved'] and kind == 'wpa2':
                    edit = Gtk.Button(icon_name='document-edit-symbolic',
                                      tooltip_text='Enter a different password', valign=Gtk.Align.CENTER)
                    edit.add_css_class('flat')
                    edit.connect('clicked', lambda _, n=network: self.join(n, True))
                    row.add_suffix(edit)
            row.set_activatable(not network['connected'] and kind != 'unsupported')
            row.connect('activated', lambda _, n=network: self.join(n))
            self.group.add(row)
            self.rows.append(row)
            if self.target == network['ssid_hex']:
                self.target = None
                GLib.idle_add(lambda n=network: (self.join(n), False)[1])
        if not self.rows:
            self.message.set_text('No visible networks yet. Refresh to scan nearby Wi-Fi.')

    def join(self, network, edit=False):
        if self.pending or network['connected'] or network['security'] == 'unsupported':
            return
        if network['saved'] and not edit:
            self.connect_network(network, '', False)
            return
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True,
                                   heading='Join ' + network['name'] + '?',
                                   body='Enter the Wi-Fi password.' if network['security'] == 'wpa2'
                                   else 'This is an open network. Other people may be able to observe your traffic.')
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        password = Gtk.PasswordEntry(show_peek_icon=True, hexpand=True)
        if network['security'] == 'wpa2':
            content.append(password)
        remember = Gtk.CheckButton(label='Remember this network', active=True)
        content.append(remember)
        dialog.set_extra_child(content)
        dialog.add_response('cancel', 'Cancel')
        dialog.add_response('join', 'Join Network')
        dialog.set_response_appearance('join', Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response('join')
        dialog.set_close_response('cancel')
        if network['security'] == 'wpa2':
            dialog.set_response_enabled('join', False)
            password.connect('notify::text', lambda *_: dialog.set_response_enabled(
                'join', 8 <= len(password.get_text()) <= 63 and password.get_text().isascii()))
        def response(_, choice):
            if choice == 'join':
                secret = password.get_text()
                password.set_text('')
                self.connect_network(network, secret, remember.get_active())
        dialog.connect('response', response)
        dialog.present()

    def connect_network(self, network, password, remember):
        self.message.set_text('Joining ' + network['name'] + '…')
        def complete(result):
            self.message.set_text(result['message'])
            self.load(False)
        self.request('Connect', GLib.Variant('(sssb)', (
            network['ssid_hex'], network['security'], password, remember)), complete)


def signal_icon(strength):
    level = 'excellent' if strength >= 75 else 'good' if strength >= 50 else 'ok' if strength >= 25 else 'weak'
    return f'network-wireless-signal-{level}-symbolic'


def main():
    app = Airwave()
    # The optional raw SSID hex is handled above, never as an application option.
    raise SystemExit(app.run([sys.argv[0]]))


if __name__ == '__main__':
    main()
