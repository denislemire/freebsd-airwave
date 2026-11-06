#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
set -eu
tmp=$(mktemp -d)
number=$((90 + $$ % 100))
export DISPLAY=:$number
export XAUTHORITY=$tmp/auth
touch "$XAUTHORITY"
xauth -f "$XAUTHORITY" add "$DISPLAY" MIT-MAGIC-COOKIE-1 "$(openssl rand -hex 16)"
Xvfb "$DISPLAY" -screen 0 1280x900x24 -nolisten tcp -auth "$XAUTHORITY" >"$tmp/log" 2>&1 &
server=$!
cleanup() {
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
    cat "$tmp/log"
    rm -rf "$tmp"
}
trap cleanup EXIT HUP INT TERM
tries=0
while [ ! -S "/tmp/.X11-unix/X$number" ]; do
    kill -0 "$server"
    tries=$((tries+1))
    [ "$tries" -lt 30 ] || exit 1
    sleep 1
done
"$@"
