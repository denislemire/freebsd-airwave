#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
set -eu
export PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
[ "$(uname -s)" = FreeBSD ]
mkdir -p dist
{
    id -u
    freebsd-version -kru
    uname -v
    python3.12 --version
    git rev-parse HEAD
    git status --short
    pkg query '%n %v' python312 py312-pygobject gtk4 libadwaita gjs polkit
} > dist/provenance.txt
make PYTHON=/usr/local/bin/python3.12 all test
dbus-run-session -- env PYTHONPATH=. python3.12 tools/test-service.py -v
python3.12 - <<'PY'
import json
import xml.etree.ElementTree as ET
for name in ['org.freebsd.Airwave1.conf', 'org.freebsd.airwave.policy']:
    ET.parse('share/' + name)
json.load(open('extension/metadata.json'))
PY
gjs -c 'const GLib = imports.gi.GLib; const [ok, data] = GLib.file_get_contents("extension/extension.js"); Reflect.parse(new TextDecoder().decode(data), {sourceType: "module"});'
# Real GTK4/libadwaita layout and screenshot, on a disposable X server.
sh tools/with-xvfb.sh dbus-run-session -- env GSK_RENDERER=cairo PYTHONPATH=. python3.12 tools/test-ui.py
sh tools/with-xvfb.sh dbus-run-session -- env PYTHONPATH=. python3.12 tools/test-shell.py
sh tools/package-freebsd.sh
# Install/uninstall in the disposable machine, without enabling service or desktop.
sudo pkg add -f dist/freebsd-airwave-0.1.0.a1.pkg
/usr/local/bin/python3.12 -c 'import sys; sys.path.insert(0,"/usr/local/lib/airwave"); from airwave import core, app, service'
sudo sh tools/test-installed.sh
sudo pkg delete -y freebsd-airwave
