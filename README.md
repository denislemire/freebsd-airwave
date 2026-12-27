# Airwave

**Wi-Fi, at home on FreeBSD.** A small network menu in GNOME's top-right Quick
Settings, with a native GTK4/libadwaita companion for joining networks.

Original BSD-2-Clause code. Native C client and daemon. GNOME Shell 47, 49 and 51.

![Airwave in GNOME Quick Settings](docs/images/quick-settings.png)

Real GNOME 47 rendering with synthetic network names in a FreeBSD test VM.

- Nearby networks, current connection, signal strength and saved networks.
- Select a network from Quick Settings; enter a password only when needed.
- WPA2 Personal and explicitly confirmed open networks. Enterprise, WEP, OWE,
  hidden SSIDs and WPA3-only provisioning are deliberately unsupported.
- Preserve existing supplicant configuration; store remembered profiles privately.
- Failed association requests the prior network again.
  Recovery is best-effort, not a guarantee of restored Internet access.

## Install an alpha package

Native CircleCI artifacts contain the `.pkg`, matching source archive, hashes,
provenance and a real GTK rendering using synthetic networks. Validate on a
spare machine before installing on a working Wi-Fi laptop.

On **FreeBSD, as root**, after verifying the downloaded artifact checksum:

```sh
pkg add ./freebsd-airwave-0.1.0.a4.pkg
/usr/local/libexec/airwave-setup-account
sysrc airwaved_enable=YES
# Optional if the interface is not wlan0:
sysrc airwaved_interface=wlan0
gdbus call --system --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ReloadConfig
```

Before starting the service, configure the existing supplicant control socket for
the dedicated airwave group. On hosts using the directory-based setting, use
`ctrl_interface=DIR=/var/run/wpa_supplicant GROUP=airwave` and apply it during
a network maintenance window. Keep the socket directory root-owned. Check the
actual interface socket grants the service account access. The package leaves
supplicant configuration and running Wi-Fi untouched. Then run
`service airwaved start`. The host handles DHCP and IPv6.

When upgrading from Python, the old mode-0600 store may exist at
`/var/db/airwave/networks.json`. With both services stopped, copy that file
with `install -o airwave -g airwave -m 0600` to
`/var/db/airwave-service/networks.json` only if the destination does not already
exist. The daemon reads legacy entries in place in the copied file.

As your **normal GNOME user**, enable the extension and open Quick Settings:

```sh
gnome-extensions enable airwave@denislemire.github.io
```

GNOME on Wayland may require logging out and back in to discover a newly
installed system extension. Save your work first. The app is also available in
the applications grid as **Airwave**, or with `airwave`.

## Build and validate

```sh
make all test
# Disposable FreeBSD CI VM only: builds and installs/uninstalls a test package.
sh tools/ci-freebsd.sh
```

The CircleCI workflow targets Denis's **local CircleCI Server**, using its
`freebsd.medium` KubeVirt executor and `freebsd-15.1:current` image. It does not
publish packages to an existing repository or change laptop networking.
The ports overlay is a source-checkout development recipe, not a submitted port
or immutable release port. See [design and security](docs/design.md),
[prior art](docs/prior-art.md) and [validation](docs/validation.md).

### Translations

Interface text uses gettext and follows the session language. English is the
fallback for anything untranslated. To add a language, append its code to
`po/LINGUAS`, then:

```sh
make update-po LINGUAS=
msginit --locale=es --input=work/freebsd-airwave.pot --output-file=po/es.po
```

Edit the new catalog and run `make test`. After changing interface text, run
`make update-po` to refresh the catalogs.

The default build includes DWARF symbols and frame pointers. For source-level
debugging, build from a checkout at `/usr/src/airwave`, keep the source at that
path, and run `lldb /usr/local/bin/airwave` as your desktop user. At the LLDB
prompt, `breakpoint set --name render` and `run` stop at network list rendering.
Use a synthetic network while inspecting memory.
