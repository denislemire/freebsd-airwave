#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
# Run once as administrator before starting the service.
set -eu
pw groupshow airwave >/dev/null 2>&1 || pw groupadd airwave
pw usershow airwave >/dev/null 2>&1 ||
    pw useradd airwave -g airwave -d /nonexistent -s /usr/sbin/nologin -w no
[ "$(id -Gn airwave)" = airwave ]
[ "$(id -u airwave)" -ne 0 ]
install -d -o airwave -g airwave -m 0700 /var/db/airwave-service
