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

Unprivileged native VM validation passed 13 core tests, all five private-D-Bus
checks and GTK4/libadwaita widget/rendering checks. A baseline nested GNOME run
also failed before enabling Airwave. LLDB located the wait in PulseAudio's
synchronous X11 property lookup while Shell's own Xwayland server needed its
blocked main loop. The test now uses `--no-x11` and an explicit absent test pulse
socket; this changes no host audio configuration. It also uses in-memory
GSettings plus Shell's enableExtension API. Changing XDG_CONFIG_HOME in only a
client subprocess did not isolate dbus-activated dconf; the temporary Airwave
entry was removed from the dedicated test account. The final harness persists
no preferences. GNOME47.10 then passed real extension enable/render/menu/disable/
re-enable. Missing screencast/IBus/calendar services produce separate test-session
warnings, not a warning-free general desktop certification.

A further regression covers restoring a remembered password alongside an older
administrator-owned profile for the same SSID. Airwave marks its own profiles
with random id_str values, so service restarts reuse the correct managed profile;
matching a name alone must not discard an updated password. Local core total:14.

Final product snapshot `4da7a70` passed 15 core tests, all five private-D-Bus
checks, real GTK rendering and the real GNOME47 extension lifecycle in the same
ordinary-user native VM. A private system-bus address makes the nested test
independent of host desktop services; it was explicitly tested. The extra core
regression keeps same-name open/secured entries distinct for both current and
saved state, so a secured profile cannot bypass an open-network confirmation.
Menu opening now requests a fresh scan; a busy backend displays updating state.
Native rootless packaging succeeded again from this clean immutable snapshot.
The installer also passed nondefault PREFIX and absolute-interpreter checks.

CI7 passed core/D-Bus/GTK checks but its preserved compositor log showed that the
fresh CI image had no system bus. The corrected private-bus harness resolves
this environment dependency; this is distinct from an Airwave extension defect.
The rc lifecycle test uses service's transient `-E airwaved_enable=YES` for
quietstart, which honors enable policy, without editing rc.conf. Cancellation
acknowledgements were not assumed to stop already-dispatched jobs; actual build
states were rechecked and superseded running jobs canceled again as needed.

CI9 built and installed its package after passing the actual GTK and GNOME tests.
The next step exposed an incorrect assumption: FreeBSD's dbus rc script has no
reload directive. Installed-policy refresh and the README now use the standard
org.freedesktop.DBus.ReloadConfig operation, keeping existing bus connections.
The unsupported rc invocation remains preserved in CI9 rather than counted as a
service-policy pass.

CI12 passed all15 core/five D-Bus tests, GTK rendering, GNOME lifecycle, package
creation/installation, daemon startup/status, installed policy enumeration and
real nobody-user rejection. Its faststart test then correctly encountered the
disabled-by-default service policy. Both faststart and quietstart test invocations
now receive the same transient service `-E airwaved_enable=YES` override; normal
installation remains opt-in. This is a test invocation correction, not permission
to call the failed full workflow green. The downloaded CI12 source archive was
independently matched to the complete Git tree, and every package payload byte,
launcher/template, mode and ownership name was checked against its pinned source.

The independent archive audit initially assumed numeric uid/gid0 in the tar
headers. Current pkg normalizes those fields to65534 while storing the explicit
root/wheel ownership names; both ordinary-user and root CI archives showed that
same representation. The archive verifier now checks the ownership names, payload
and modes, while the installed lifecycle check additionally asserts actual
uid/gid0 for every file reported by pkg. Archive metadata and installed ownership
are distinct evidence; the numeric-header assumption was not a package failure.

## Native C development build, November 27, 2026 UTC

On FreeBSD 15.2-STABLE (kernel and userland), Clang 21.1.8 compiled the native
client and daemon with DWARF and frame pointers against glib 2.90.1, json-c
0.19, GTK 4.24.1 and libadwaita 1.10.0. The Python 3.12 private-bus harness ran
the C daemon with a synthetic datagram supplicant. It checked original-sender
authorization, rejection before mutation, display and raw identity for binary
names, rollback, derived-key storage permissions and restoration after restart.
The GTK rendering test exercised plain-text network rows and generated a PNG.
The first synthetic ordering assertion exposed an unsupported profile being
labelled saved. The corrected build passed. These results cover synthetic
association and local rendering. Radio and IPv4/IPv6 acceptance remain pending.

The first /usr/src build exposed bmake redirecting relative paths to the kernel
object tree. After setting .OBJDIR explicitly, the build and private-bus checks
passed under /usr/src/airwave. LLDB resolved render in the installed unstripped
client to /usr/src/airwave/src/app.c and displayed its local variables.
