# Design and security

Airwave’s GTK client runs as the desktop user. The system bus permits the
dedicated airwave account to own org.freebsd.Airwave1. Before reading or
changing wireless state, the C daemon asks Polkit to authorize the original
unique system-bus sender. The daemon serializes transactions on a worker
thread. A client closing its window leaves the service in charge of rollback.

Both binaries reject root and set-ID execution and disable core dumps. Live LLDB
sessions can still inspect process memory, including credentials. Use synthetic
networks for debugging. The dedicated account needs access to the supplicant
control socket and its private profile store. Anyone able to run code as that
account has the control authority of the whole socket. Keep interactive users
out of its group. Host networking manages DHCP and IPv6 through existing FreeBSD
configuration. Airwave reports association only.

An SSID is 1–32 bytes. Only validated lowercase hexadecimal identifiers enter
supplicant commands. The GTK client displays plain text. The Shell launches an
argument vector containing the hexadecimal name and selected security type.
Display conversion replaces control and invalid characters. Association checks
both raw identity and security against a fresh snapshot. Only known open and
RSN-PSK capabilities are provisioned. For existing profiles, key management NONE
alone is ambiguous with static WEP, so Airwave only reuses marked open profiles.
An administrator-provisioned open network requires explicit confirmation.

A failed transaction requests the previous selection and restores enablement.
Each datagram exchange uses a private temporary socket and bounded send/receive
timeouts. A successful association can be remembered in the dedicated account’s
mode-0700 directory. Mode-0600 profile files are replaced atomically. A derived
PSK is a credential. It is never passed to a shell, logged, or included in the
D-Bus snapshot. Airwave does not issue SAVE_CONFIG or edit the host supplicant
configuration. Existing root-owned stores remain available for explicit migration.
