# SPDX-License-Identifier: BSD-2-Clause
"""Run the real extension in a private GNOME session with synthetic networks."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import gi
from gi.repository import Gio, GLib

uuid = 'airwave@denislemire.github.io'
root = Path.cwd()
language = sys.argv[1] if len(sys.argv) == 2 else 'C'
actions, suffix = {'C': (['Refresh networks', 'All networks…'], ''),
                   'pt_BR': (['Atualizar redes', 'Todas as redes…'], '-pt_BR')}[language]
private = Path(tempfile.mkdtemp(prefix='airwave-shell-'))
env = dict(os.environ, XDG_DATA_HOME=str(private/'data'), XDG_CONFIG_HOME=str(private/'config'),
           XDG_CACHE_HOME=str(private/'cache'), XDG_RUNTIME_DIR=str(private/'runtime'),
           DBUS_SYSTEM_BUS_ADDRESS=os.environ['DBUS_SESSION_BUS_ADDRESS'],
           LIBGL_ALWAYS_SOFTWARE='1', GSK_RENDERER='cairo',
           PULSE_SERVER='unix:/tmp/airwave-ci-no-pulse', GSETTINGS_BACKEND='memory',
           LC_ALL=language + '.UTF-8')
env.pop('LANGUAGE', None)
Path(env['XDG_RUNTIME_DIR']).mkdir(mode=0o700)
extdir = Path(env['XDG_DATA_HOME'])/'gnome-shell/extensions'/uuid
shutil.copytree(root/'extension', extdir)
shutil.copytree(root/'work/locale', extdir/'locale')
# Only this private dbus-run-session and temporary settings database use unsafe mode.
log = open(root/'dist/gnome-shell-test.log', 'w')
mode = os.environ.get('AIRWAVE_TEST_SHELL_MODE', 'nested')
if mode not in ('nested', 'headless'):
    raise RuntimeError('Unsupported test compositor mode')
shell_args = ['--nested'] if mode == 'nested' else ['--headless', '--virtual-monitor=1280x720']
shell = subprocess.Popen(['gnome-shell', *shell_args, '--wayland', '--no-x11', '--unsafe-mode',
                          '--wayland-display=airwave-ci'], env=env, stdout=log, stderr=log)
conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def evaluate(code):
    reply = conn.call_sync('org.gnome.Shell', '/org/gnome/Shell', 'org.gnome.Shell',
        'Eval', GLib.Variant('(s)', (code,)), GLib.VariantType.new('(bs)'),
        Gio.DBusCallFlags.NONE, 2000, None).unpack()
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
            if state == 6:
                evaluate("Main.extensionManager.enableExtension('"+uuid+"')")
            print('Extension state:', state, flush=True)
            if state == 1:
                break
            if state == 3:
                raise RuntimeError('Extension failed to enable')
        except GLib.Error as error:
            print('Shell probe:', error.message, flush=True)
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
    code += 'e._cancel.cancel(); e._cancel=null; e._realRefresh=e._refresh; e._refresh=()=>{};'
    code += 'e._render('+json.dumps(snapshot)+');'
    code += "Main.panel.statusArea.quickSettings.menu.open(); e._indicator.toggle.menu.open(); return {title:e._indicator.toggle.title,subtitle:e._indicator.toggle.subtitle,checked:e._indicator.toggle.checked,"
    code += "actions:e._indicator.toggle.menu._getMenuItems().slice(-2).map(i=>i.label.text)};})()"
    result = evaluate(code)
    assert result == {'title': 'Wi-Fi', 'subtitle': 'Workshop', 'checked': True, 'actions': actions}, result
    time.sleep(1)
    image_path = str(root/f'dist/airwave-quick-settings{suffix}.png')
    image_reply = conn.call_sync('org.gnome.Shell.Screenshot', '/org/gnome/Shell/Screenshot',
        'org.gnome.Shell.Screenshot', 'Screenshot', GLib.Variant('(bbs)', (False, False, image_path)),
        GLib.VariantType.new('(bs)'), Gio.DBusCallFlags.NONE, 5000, None).unpack()
    assert image_reply[0], image_reply
    evaluate("(() => {const e=Main.extensionManager.lookup('"+uuid+"').stateObj; e._refresh=e._realRefresh; e.disable(); return true;})()")
    assert evaluate("Main.extensionManager.lookup('"+uuid+"').stateObj._indicator === null") is True
    evaluate("Main.extensionManager.lookup('"+uuid+"').stateObj.enable(); true")
    assert evaluate("Main.extensionManager.lookup('"+uuid+"').stateObj._indicator !== null") is True
    version = conn.call_sync('org.gnome.Shell', '/org/gnome/Shell',
        'org.freedesktop.DBus.Properties', 'Get',
        GLib.Variant('(ss)', ('org.gnome.Shell', 'ShellVersion')), None,
        Gio.DBusCallFlags.NONE, 5000, None).unpack()[0]
    if isinstance(version, GLib.Variant):
        version = version.unpack()
    assert version.split('.')[0] in json.load(open('extension/metadata.json'))['shell-version'], version
    print(f'Real GNOME {version} extension enable/render/menu/disable/re-enable passed ({language})')
finally:
    shell.terminate()
    try:
        shell.wait(timeout=10)
    except subprocess.TimeoutExpired:
        shell.kill()
        shell.wait(timeout=5)
    log.close()
    shutil.rmtree(private)
