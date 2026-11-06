# Airwave working rules

- Use Denis's Hindsight memory skill before substantial work; recall supplies
  continuity, while source, CI and live inspection establish current state.
- Keep original application code BSD-2-Clause. Use native FreeBSD facilities,
  GTK4/libadwaita and the GNOME Shell API; preserve dependency attribution.
- CI is the existing local CircleCI Server at circle.ehws.generic.business,
  `freebsd.medium`, `freebsd-15.1:current`. Do not onboard onto CircleCI Cloud.
- Authenticate the original unique system-bus sender with Polkit. Never accept
  arbitrary shell commands or privileged paths from the UI. Keep credential data
  out of arguments, logs, snapshots, source and committed evidence.
- Preserve existing supplicant profiles/configuration. New root-owned profiles
  must be private and atomic; match raw SSID bytes and security type. Refuse
  unsupported operations rather than silently weakening network security.
- Use immutable source snapshots and generic FreeBSD VMs for routine work.
  Tests use synthetic networks/private buses. GSettings in a subprocess is not
  isolated from a bus-activated dconf daemon by changing XDG_CONFIG_HOME alone;
  the Shell harness deliberately uses the memory backend.
- The physical hpbsd laptop has parallel kernel work. Hardware rollout and
  network-disrupting acceptance require a coordinated window, preserved matching
  evidence, detached observer/recovery guard, bounded waits and concrete console
  recovery instructions, following hpbsd-lab/AGENTS.md. Cover IPv4 and IPv6,
  both traffic directions, integrity, reconnects and recovery interventions.
- Release packages come from successful native CI with matching source, hashes
  and provenance. A VM/synthetic pass is not proof of real radio or IP reliability.
  Do not install an ad hoc source-tree build on the laptop.
- Honor DESTDIR/PREFIX, verify package ownership and install/uninstall behavior.
  Record actual kernel/userland/interpreter/dependency/source versions; an image
  alias is not proof of the running version. Inspect final diffs and meaningful
  checks, preserving failures and honest limitations.
- Author/committer: Denis Lemire <denis@lemire.name>. Use the configured signing
  key and DCO sign-off; never disable signing to bypass a failure.
- Keep identifying raw captures under gitignored captures/private/. Update
  validation and durable memory with accurately dated lifecycle outcomes.
