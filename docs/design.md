# Design and boundaries

GNOME extension (user) → system D-Bus → Airwave service (root) → existing
wpa_supplicant Unix control socket. The separate GTK4 app owns password entry;
passwords never enter process arguments or the extension. Local active desktop
sessions are authorized by Polkit against the original unique system-bus sender.
Remote/inactive sessions are denied by default; local administrator policy can
override this. The system bus restricts name ownership to root. Neither UI is root.

The service serializes operations with one worker and rejects concurrent calls.
OS/socket operations run outside the GTK/GLib main loop. Requests are bounded;
control replies time out in three seconds, association in 45 seconds, DHCP rc
restart in 20 seconds. A lost UI does not abandon the rollback code. Network
failure recovery remains best-effort, and a system crash can interrupt it.

SSID bytes are hex-encoded in commands, not shell-quoted or interpolated into a
shell. WPA2 passphrases become PBKDF2 PSKs before reaching the supplicant. The
control client's socket lives in a private temporary directory. No arbitrary
command/path/interface is accepted from the UI. Root selects one configured
interface at service startup. Responses never contain profile credentials.

New profiles start disabled. A successful SELECT_NETWORK disables other profiles;
Airwave re-enables only those previously enabled. On association or address
renewal failure it removes its new profile, selects the prior profile and requests
address renewal again. It leaves pre-existing profile contents intact. Remembered
profiles use atomic mode-0600 JSON under /var/db/airwave in a mode-0700 directory;
PSKs are credentials, not encryption at rest. Existing /etc/wpa_supplicant.conf
is never read, rewritten, backed up or exported. SAVE_CONFIG is never issued.
Stored profiles are imported on the first authorized service operation after a
restart; normal Shell startup polling supplies that request. Startup before the
supplicant socket is ready returns an error and retries on the next poll.

Scan requests use cached SCAN_RESULTS after a short wait. The UI labels them as
latest available results, not proof of completion. SSIDs are grouped by raw bytes
and security type; similar names must never cause open/secure downgrade. Newly
provisioned WPA2 profiles explicitly require RSN. Saved profiles are checked for
matching key management/protocol before selection. WPA3 transition networks use
WPA2 deliberately in this alpha. Native WPA3 support requires separate work.

Association plus a successful dhclient rc invocation is not proof of working
IPv4 or IPv6, DNS or Internet access. Full laptop acceptance must exercise both
address families, bidirectional traffic, integrity, reconnects, wrong-password
recovery, boot persistence, session authorization and extension lifecycle.
