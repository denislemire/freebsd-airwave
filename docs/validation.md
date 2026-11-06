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

## GNOME49 compatibility candidate — November6,2026

State: native VM extension verified; alpha2 CI/release and laptop installation
remain open. The isolated candidate keeps GNOME47 compatibility and additionally
accepts49 in extension metadata. It does not introduce a radio/backend change.

On FreeBSD15.2-PRERELEASE stable/15-n286624-646a485c3b2f, actual Shell49.10,
Mutter49.8, GJS1.86.0 and GLib2.88.3, the real extension enabled, rendered
reviewed synthetic network rows, opened Quick Settings and its menu, captured
a screenshot, then disabled and re-enabled successfully. The final test queried
Shell's real D-Bus ShellVersion49.10 and checked it against supported metadata.
The headless renderer uses a private bus/profile and memory settings; unsafe
Eval mode is confined to that disposable test. No laptop, supplicant, network
profile, real SSID or radio operation was used as test input.

The default CI harness retains nested rendering for its existing47 executor;
AIRWAVE_TEST_SHELL_MODE=headless selects the same extension assertions in a VM
without Xvfb. Unsupported test modes are rejected. Fifteen core unit tests passed
locally. This does not establish hardware reconnects, throughput, IPv6 reliability
or supported security modes beyond the existing backend's explicit contract.

This worktree also carries forward the other chat's reviewed pending bytecode
cleanup: installed launchers suppress unregistered application cache files,
and native CI checks complete registered-file and bytecode removal after uninstall.
The original main checkout's staged work is preserved. Alpha2 changes the package
version so its bytes cannot be confused with the earlier alpha1 CI artifacts.
