#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
set -eu
export PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
[ "$(uname -s)" = FreeBSD ]
mkdir -p dist
{
    id -u
    freebsd-version -kru
    cc --version
    uname -v
    python3.12 --version
    git rev-parse HEAD
    git status --short
    pkg query '%n %v' python312 py312-pygobject gtk4 libadwaita gjs polkit glib json-c
} > dist/provenance.txt
make PYTHON=/usr/local/bin/python3.12 all test
python3.12 - <<'PY'
import json
import xml.etree.ElementTree as ET
for name in ['org.freebsd.Airwave1.conf', 'org.freebsd.airwave.policy']:
    ET.parse('share/' + name)
json.load(open('extension/metadata.json'))
PY
# The real Shell test below imports the ES module with the correct GNOME resources.
# Real GTK4/libadwaita layout and screenshot, on a disposable X server.
sh tools/with-xvfb.sh dbus-run-session -- env GSK_RENDERER=cairo work/test-ui
sh tools/with-xvfb.sh dbus-run-session -- env GSK_RENDERER=cairo work/test-ui pt_BR
sh tools/with-xvfb.sh dbus-run-session -- env PYTHONPATH=. python3.12 tools/test-shell.py
sh tools/with-xvfb.sh dbus-run-session -- env PYTHONPATH=. python3.12 tools/test-shell.py pt_BR
sh tools/package-freebsd.sh
# Install/uninstall in the disposable machine, without enabling service or desktop.
sudo pkg add -f dist/freebsd-airwave-0.1.0.a4.pkg
file /usr/local/bin/airwave /usr/local/sbin/airwaved | grep -q "not stripped"
sudo sh tools/test-installed.sh
pkg query '%Fp' freebsd-airwave >dist/installed-files.txt
sudo pkg delete -y freebsd-airwave
while IFS= read -r path; do
    [ ! -e "$path" ]
done <dist/installed-files.txt
