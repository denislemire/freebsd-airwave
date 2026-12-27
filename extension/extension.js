// SPDX-License-Identifier: BSD-2-Clause
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';
import {Extension, gettext as _} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {QuickMenuToggle, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';

const BUS = 'org.freebsd.Airwave1';
const PATH = '/org/freebsd/Airwave1';
const PROGRAM = '%%PREFIX%%/bin/airwave';
const Toggle = GObject.registerClass(class AirwaveToggle extends QuickMenuToggle {
    _init() {
        super._init({title: _('Wi-Fi'), subtitle: 'FreeBSD',
            iconName: 'network-wireless-symbolic', toggleMode: false});
        this.menu.setHeader('network-wireless-symbolic', _('Wi-Fi'), _('Airwave for FreeBSD'));
        this.connect('clicked', () => this.menu.open());
    }
});
const Indicator = GObject.registerClass(class AirwaveIndicator extends SystemIndicator {
    _init() {
        super._init();
        this.icon = this._addIndicator();
        this.icon.icon_name = 'network-wireless-symbolic';
        this.toggle = new Toggle();
        this.quickSettingsItems.push(this.toggle);
    }
});

export default class AirwaveExtension extends Extension {
    enable() {
        this._cancel = new Gio.Cancellable();
        this._indicator = new Indicator();
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);
        this._indicator.toggle.menu.connect('open-state-changed', (_, open) => {
            if (open) this._refresh(true);
        });
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 15, () => {
            this._refresh(false);
            return GLib.SOURCE_CONTINUE;
        });
        this._refresh(false);
    }

    _launch(ssid = null, security = null) {
        const argv = [PROGRAM];
        if (ssid && security) argv.push(ssid, security);
        Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE);
        Main.panel.closeQuickSettings();
    }

    _refresh(scan) {
        if (this._pending || !this._indicator) return;
        this._pending = true;
        const cancel = this._cancel;
        Gio.DBus.system.call(BUS, PATH, BUS, 'Snapshot',
            new GLib.Variant('(b)', [scan]), new GLib.VariantType('(s)'),
            Gio.DBusCallFlags.NONE, 10000, cancel, (connection, result) => {
                if (this._cancel !== cancel) return;
                this._pending = false;
                if (!this._indicator) return;
                try {
                    const data = JSON.parse(connection.call_finish(result).deep_unpack()[0]);
                    this._render(data);
                } catch (error) {
                    if (Gio.DBusError.get_remote_error(error) === `${BUS}.Busy`) {
                        this._indicator.toggle.subtitle = _('Updating Wi-Fi…');
                        return;
                    }
                    this._indicator.toggle.subtitle = _('Service unavailable');
                    this._indicator.toggle.menu.removeAll();
                    this._indicator.toggle.menu.addAction(_('Open Airwave…'), () => this._launch());
                }
            });
    }

    _render(data) {
        const toggle = this._indicator.toggle;
        const connected = data.state === 'COMPLETED';
        toggle.checked = connected;
        toggle.subtitle = connected ? data.ssid : _('Not connected');
        this._indicator.icon.icon_name = connected ? 'network-wireless-signal-excellent-symbolic'
            : 'network-wireless-offline-symbolic';
        toggle.menu.removeAll();
        if (!data.networks.length) {
            toggle.menu.addMenuItem(new PopupMenu.PopupMenuItem(_('No nearby networks yet'), {reactive: false}));
        }
        for (const network of data.networks.slice(0, 10)) {
            const row = new PopupMenu.PopupImageMenuItem(network.name,
                network.security === 'open' ? 'network-wireless-symbolic' : 'network-wireless-encrypted-symbolic');
            if (network.connected) row.setOrnament(PopupMenu.Ornament.CHECK);
            const bars = network.signal >= 75 ? 'excellent' : network.signal >= 50 ? 'good'
                : network.signal >= 25 ? 'ok' : 'weak';
            row.add_child(new St.Icon({icon_name: `network-wireless-signal-${bars}-symbolic`,
                style_class: 'popup-menu-icon', x_expand: true, x_align: 2}));
            row.setSensitive(!network.connected && network.security !== 'unsupported');
            row.connect('activate', () => this._launch(network.ssid_hex, network.security));
            toggle.menu.addMenuItem(row);
        }
        toggle.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        toggle.menu.addAction(_('Refresh networks'), () => this._refresh(true));
        toggle.menu.addAction(_('All networks…'), () => this._launch());
    }

    disable() {
        this._cancel?.cancel();
        if (this._timer) GLib.source_remove(this._timer);
        this._timer = null;
        this._indicator?.quickSettingsItems.forEach(item => item.destroy());
        this._indicator?.destroy();
        this._indicator = null;
        this._cancel = null;
        this._pending = false;
    }
}
