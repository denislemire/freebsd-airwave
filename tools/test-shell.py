# SPDX-License-Identifier: BSD-2-Clause
"""Run the real extension in a private nested GNOME 47 session under Xvfb."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import gi
from gi.repository import Gio, GLib

uuid = 'airwave@denislemire.github.io'
root = Path.cwd()
private = Path(tempfile.mkdtemp(prefix='airwave-shell-'))
env = dict(os.environ, XDG_DATA_HOME=str(private/'data'), XDG_CONFIG_HOME=str(private/'config'),
           XDG_CACHE_HOME=str(private/'cache'), XDG_RUNTIME_DIR=str(private/'runtime'),
           DBUS_SYSTEM_BUS_ADDRESS=os.environ['DBUS_SESSION_BUS_ADDRESS'],
           LIBGL_ALWAYS_SOFTWARE='1', GSK_RENDERER='cairo')
Path(env['XDG_RUNTIME_DIR']).mkdir(mode=0o700)
extdir = Path(env['XDG_DATA_HOME'])/'gnome-shell/extensions'/uuid
shutil.copytree(root/'extension', extdir)
# Only this private dbus-run-session and temporary settings database use unsafe mode.
subprocess.run(['gsettings', 'set', 'org.gnome.shell', 'enabled-extensions', "['"+uuid+"']"],
               env=env, check=True)
log = open(root/'dist/gnome-shell-test.log', 'w')
shell = subprocess.Popen(['gnome-shell', '--nested', '--wayland', '--unsafe-mode',
                          '--wayland-display=airwave-ci'], env=env, stdout=log, stderr=log)
conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def evaluate(code):
    reply = conn.call_sync('org.gnome.Shell', '/org/gnome/Shell', 'org.gnome.Shell',
        'Eval', GLib.Variant('(s)', (code,)), GLib.VariantType.new('(bs)'),
        Gio.DBusCallFlags.NONE, 5000, None).unpack()
    if not reply[0]:
        raise RuntimeError(reply[1])
    return json.loads(reply[1]) if reply[1] else None


try:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if shell.poll() is not None:
            raise RuntimeError('Nested GNOME exited; see gnome-shell-test.log')
        try:
            state = evaluate("Main.extensionManager.lookup('"+uuid+"')?.state")
            if state == 1:
                break
            if state == 3:
                raise RuntimeError('Extension failed to enable')
        except GLib.Error:
            pass
        time.sleep(1)
    else:
        raise RuntimeError('Extension did not enable within 60 seconds')
    snapshot = {'state': 'COMPLETED', 'ssid': 'Workshop', 'networks': [
        {'ssid_hex': '576f726b73686f70', 'name': 'Workshop', 'connected': True,
         'security': 'wpa2', 'signal': 90},
        {'ssid_hex': '436f66666565', 'name': 'Coffee & Code', 'connected': False,
         'security': 'wpa2', 'signal': 65}]}
    # Exercise real Shell widgets with reviewed synthetic SSIDs; no real wireless data.
    code = "(() => {const e=Main.extensionManager.lookup('"+uuid+"').stateObj;"
    code += 'e._render('+json.dumps(snapshot)+');'
    code += "e._indicator.toggle.menu.open(); return {title:e._indicator.toggle.title,subtitle:e._indicator.toggle.subtitle,checked:e._indicator.toggle.checked};})()"
    result = evaluate(code)
    assert result == {'title': 'Wi-Fi', 'subtitle': 'Workshop', 'checked': True}, result
    evaluate("Main.extensionManager.lookup('"+uuid+"').stateObj.disable(); true")
    assert evaluate("Main.extensionManager.lookup('"+uuid+"').stateObj._indicator === null") is True
    evaluate("Main.extensionManager.lookup('"+uuid+"').stateObj.enable(); true")
    assert evaluate("Main.extensionManager.lookup('"+uuid+"').stateObj._indicator !== null") is True
    print('Real GNOME 47 extension enable/render/menu/disable/re-enable passed')
finally:
    shell.terminate()
    try:
        shell.wait(timeout=10)
    except subprocess.TimeoutExpired:
        shell.kill()
        shell.wait(timeout=5)
    log.close()
    shutil.rmtree(private)
