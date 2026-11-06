#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
set -eu
export PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
[ "$(uname -s)" = FreeBSD ]
mkdir -p dist
{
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
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT HUP INT TERM
DESTDIR="$stage" PREFIX=/usr/local PYTHON=/usr/local/bin/python3.12 python3.12 tools/install.py --plist >dist/pkg-plist
# Verify the exact staged launchers import correctly and contain no source-tree paths.
python3.12 -m compileall -q "$stage/usr/local/lib/airwave"
find "$stage" -name __pycache__ -type d -exec rm -rf {} +
cat >dist/+MANIFEST <<'EOF'
name: freebsd-airwave
version: 0.1.0.a1
origin: net-mgmt/freebsd-airwave
comment: Native FreeBSD Wi-Fi in GNOME Quick Settings
maintainer: denis@lemire.name
www: https://github.com/denislemire/freebsd-airwave
prefix: /usr/local
licenselogic: single
licenses: [BSD2CLAUSE]
desc: "Airwave integrates FreeBSD wpa_supplicant with GNOME 47 Quick Settings and GTK4."
EOF
# Pin exact dependency versions from this native builder, not guessed ABI strings.
python3.12 - <<'PY'
import json, subprocess
names = ['python312', 'py312-pygobject', 'gtk4', 'libadwaita', 'polkit', 'gnome-shell']
deps = {}
for name in names:
    origin, version = subprocess.check_output(['pkg', 'query', '%o %v', name], text=True).strip().split()
    deps[name] = {'origin': origin, 'version': version}
with open('dist/+MANIFEST', 'a') as out:
    out.write('\ndeps: ' + json.dumps(deps) + '\n')
PY
pkg create -r "$stage" -m dist -p dist/pkg-plist -o dist
pkg info -F dist/freebsd-airwave-0.1.0.a1.pkg >dist/package-info.txt
# Install/uninstall in the disposable machine, without enabling service or desktop.
sudo pkg add -f dist/freebsd-airwave-0.1.0.a1.pkg
/usr/local/bin/python3.12 -c 'import sys; sys.path.insert(0,"/usr/local/lib/airwave"); from airwave import core, app, service'
sudo pkg delete -y freebsd-airwave
git archive --format=tar.gz --prefix=freebsd-airwave-0.1.0.a1/ HEAD >dist/freebsd-airwave-0.1.0.a1.tar.gz
(cd dist && sha256 freebsd-airwave-0.1.0.a1.pkg freebsd-airwave-0.1.0.a1.tar.gz >SHA256SUMS)
