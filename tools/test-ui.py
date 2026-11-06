# SPDX-License-Identifier: BSD-2-Clause
"""Exercise real widgets with synthetic networks; never touches the system bus."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import GLib, Gtk, Gsk
from airwave.app import Airwave

app = Airwave()
app.load = lambda scan: None
app.register(None)
app.activate(app)
networks = [
    {'name': 'Workshop', 'security': 'wpa2', 'signal': 94, 'frequency': 5180, 'saved': True, 'connected': True, 'ssid_hex': '576f726b73686f70'},
    {'name': 'Coffee & Code', 'security': 'wpa2', 'signal': 76, 'frequency': 2412, 'saved': True, 'connected': False, 'ssid_hex': '436f66666565202620436f6465'},
    {'name': 'The Reading Room', 'security': 'wpa2', 'signal': 58, 'frequency': 5180, 'saved': False, 'connected': False, 'ssid_hex': '5468652052656164696e6720526f6f6d'},
    {'name': 'City Guest', 'security': 'open', 'signal': 28, 'frequency': 2412, 'saved': False, 'connected': False, 'ssid_hex': '43697479204775657374'},
]
app.render({'state': 'COMPLETED', 'ssid': 'Workshop', 'networks': networks})
assert len(app.rows) == 4
assert not app.rows[0].get_activatable()
assert app.rows[1].get_activatable()
assert 'Connected to Workshop' == app.message.get_text()
loop = GLib.MainLoop()
errors = []

def snapshot():
    try:
        paintable = Gtk.WidgetPaintable.new(app.window)
        snapshot = Gtk.Snapshot()
        paintable.snapshot(snapshot, app.window.get_width(), app.window.get_height())
        node = snapshot.to_node()
        renderer = Gsk.Renderer.new_for_surface(app.window.get_surface())
        texture = renderer.render_texture(node, None)
        assert texture.save_to_png('dist/airwave-preview.png')
        renderer.unrealize()
    except Exception as error:
        errors.append(error)
    loop.quit()
    return False
GLib.timeout_add(1500, snapshot)
loop.run()
app.window.destroy()
if errors:
    raise errors[0]
print('GTK4/libadwaita real-widget and rendering checks passed (synthetic networks)')
