#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
# Disposable root CI VM only. Never enable services persistently.
set -eu
python3.12 - <<'PYCODE'
import os
import subprocess
paths = subprocess.check_output(['/usr/local/sbin/pkg', 'query', '%Fp', 'freebsd-airwave'], text=True).splitlines()
assert len(paths) == 10
for path in paths:
    info = os.stat(path)
    assert info.st_uid == 0 and info.st_gid == 0, path
print('Verified installed root:wheel ownership for all package files')
PYCODE
/usr/local/libexec/airwave-setup-account
service dbus onestatus >/dev/null 2>&1 || service dbus onestart
gdbus call --system --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ReloadConfig
cleanup() { service airwaved onestop || true; }
trap cleanup EXIT HUP INT TERM
service airwaved onestart
sleep 1
service airwaved onestatus
[ "$(ps -o user= -p "$(cat /var/run/airwaved.pid)" | xargs)" = airwave ]
timeout 15 pkaction --action-id org.freebsd.airwave.connect --verbose >dist/installed-action.txt
grep -q 'org.freebsd.airwave.connect' dist/installed-action.txt
# Polkit must reject a real unprivileged caller with no active desktop session.
set +e
timeout 20 sudo -u nobody gdbus call --system --dest org.freebsd.Airwave1 \
    --object-path /org/freebsd/Airwave1 --method org.freebsd.Airwave1.Snapshot false \
    >dist/installed-policy-test.txt 2>&1
result=$?
set -e
[ "$result" -ne 0 ]
grep -q 'NotAuthorized' dist/installed-policy-test.txt
service airwaved onestop
# Exercise the actual rc.subr invocation variants used by recovery/startup.
service -E airwaved_enable=YES airwaved faststart
sleep 1
service airwaved onestatus
service airwaved onestop
service -E airwaved_enable=YES airwaved quietstart
sleep 1
service airwaved onestatus
service airwaved onestop
trap - EXIT HUP INT TERM
