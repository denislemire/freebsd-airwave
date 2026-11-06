# SPDX-License-Identifier: BSD-2-Clause
"""DESTDIR/PREFIX installer shared by native packages and source installs."""
import os
from pathlib import Path
import shutil
import sys

root = Path(__file__).resolve().parent.parent
stage = Path(os.environ.get('DESTDIR', '/'))
prefix = os.environ.get('PREFIX', '/usr/local')
python = shutil.which(os.environ.get('PYTHON', '/usr/local/bin/python3.12'))
if not python:
    raise SystemExit('Python interpreter was not found')
base = stage / prefix.lstrip('/')
files = []


def put(source, target, mode=0o644, replace=False):
    dest = base / target
    dest.parent.mkdir(parents=True, exist_ok=True)
    content = (root / source).read_text()
    if replace:
        content = content.replace('%%PREFIX%%', prefix).replace('%%PYTHON%%', python)
    dest.write_text(content)
    dest.chmod(mode)
    files.append(str(dest.relative_to(base)))


for name in ['__init__.py', 'core.py', 'app.py', 'service.py']:
    put('airwave/' + name, 'lib/airwave/airwave/' + name)
for command, module, directory in [('airwave', 'app', 'bin'), ('airwaved', 'service', 'sbin')]:
    dest = base / directory / command
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(f'#!{python}\nimport sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, {str(prefix + "/lib/airwave")!r})\nfrom airwave.{module} import main\nmain()\n')
    dest.chmod(0o755)
    files.append(str(dest.relative_to(base)))
put('share/airwaved.in', 'etc/rc.d/airwaved', 0o755, True)
put('share/org.freebsd.Airwave1.conf', 'etc/dbus-1/system.d/org.freebsd.Airwave1.conf')
put('share/org.freebsd.airwave.policy', 'share/polkit-1/actions/org.freebsd.airwave.policy')
put('share/org.freebsd.Airwave.desktop', 'share/applications/org.freebsd.Airwave.desktop')
for name in ['extension.js', 'metadata.json']:
    put('extension/' + name, 'share/gnome-shell/extensions/airwave@denislemire.github.io/' + name, replace=True)
put('LICENSE', 'share/licenses/freebsd-airwave/LICENSE')
if '--plist' in sys.argv:
    print('@owner root\n@group wheel\n' + '\n'.join(sorted(files)))
