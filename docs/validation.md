# Validation — November 5, 2026

Initial local protocol/transaction tests cover SSID decoding and binary identity,
security refusal/downgrade prevention, strongest-AP grouping, malformed results,
password limits, Unix datagram privacy, command/interface injection, private
atomic profile storage, successful selection, setup/DHCP/association failures,
and preservation of disabled profile state. The restricted local runner initially
blocked creation of a Unix socket; that is a tooling restriction, not a Wi-Fi
failure. The unrestricted test rerun and native CI results are recorded below.

Native CI also validates real GTK4 widgets and renders a synthetic network list,
checks XML/metadata and JavaScript syntax, creates a FreeBSD pkg with dependency
versions from the builder, installs/imports/uninstalls it and records provenance.
The rendering does not establish real wireless connectivity or GNOME extension
compatibility. Real Shell lifecycle/Polkit and physical radio tests remain open
until separately recorded. No laptop configuration is changed by these tests.

The first native build exposed stale dependency names: the live package catalogue
uses `py312-pygobject` (not `py311-gobject3`) and `xorg-vfbserver` (no `xvfb-run`
package). Corrected the dependency/interpreter pin against live FreeBSD package
metadata and added a bounded, authenticated private Xvfb runner. The first native
failure is retained as CI1; it does not represent a passed build.
