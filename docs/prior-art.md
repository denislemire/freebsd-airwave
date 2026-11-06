# Prior art reviewed — November 5, 2026

- [wifimgr](https://opal.com/src/wifimgr/) is an established GUI for managing
  wpa_supplicant.conf. It already solves network configuration. Its upstream
  documentation describes it as a configuration editor; that differs from a
  live GNOME Quick Settings surface backed by a narrow service.
- [GhostBSD NetworkMgr](https://github.com/GhostBSD/networkmgr) is a Python/GTK3
  manager for FreeBSD, GhostBSD and DragonFlyBSD. It supports rc and OpenRC;
  its README requires wheel-group membership. This is the closest FreeBSD
  desktop prior art, and a reasonable existing option for a general manager.
- [wpa_supplicant's control interface](https://w1.fi/wpa_supplicant/devel/ctrl_iface_page.html)
  already provides scanning, profiles and selection. Airwave reuses that native
  backend instead of implementing radio management or parsing ifconfig tables.
- [GNOME Quick Settings extension guidance](https://gjs.guide/extensions/topics/quick-settings.html)
  provides the extension interface to the existing system menu.
- [Wifibox](https://github.com/pgj/freebsd-wifibox) drives hardware through a
  Linux guest. This solves a different problem; Airwave controls the host's
  existing native FreeBSD wireless stack.

The incremental contribution is GNOME integration, a modern native GTK4 password
surface, original-sender Polkit authorization, bounded switching and packaging.
These are design goals to validate, not a claim of superiority or complete
feature parity. No upstream implementation source was copied. Protocol and GNOME
API documentation informed original code; all project source is BSD-2-Clause.
