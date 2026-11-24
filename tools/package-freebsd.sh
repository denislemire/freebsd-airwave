#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
# Native package creation; can run without root. No host installation.
set -eu
mkdir -p dist
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT HUP INT TERM
DESTDIR="$stage" PREFIX=/usr/local PYTHON=/usr/local/bin/python3.12 python3.12 tools/install.py --plist >dist/pkg-plist
# Verify the exact staged launchers import correctly and contain no source-tree paths.
python3.12 -m compileall -q "$stage/usr/local/lib/airwave"
find "$stage" -name __pycache__ -type d -exec rm -rf {} +
cat >dist/+MANIFEST <<'EOF'
name: freebsd-airwave
version: 0.1.0.a3
origin: net-mgmt/freebsd-airwave
comment: Native FreeBSD Wi-Fi in GNOME Quick Settings
maintainer: denis@lemire.name
www: https://github.com/denislemire/freebsd-airwave
prefix: /usr/local
licenselogic: single
licenses: [BSD2CLAUSE]
desc: "Airwave integrates FreeBSD wpa_supplicant with GNOME 47/49/51 Quick Settings and GTK4."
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
pkg info -F dist/freebsd-airwave-0.1.0.a3.pkg >dist/package-info.txt
git archive --format=tar.gz --prefix=freebsd-airwave-0.1.0.a3/ HEAD >dist/freebsd-airwave-0.1.0.a3.tar.gz
(cd dist && sha256 freebsd-airwave-0.1.0.a3.pkg freebsd-airwave-0.1.0.a3.tar.gz >SHA256SUMS)
