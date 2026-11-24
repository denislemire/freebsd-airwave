# Airwave

**Wi-Fi, at home on FreeBSD.** A small network menu in GNOME's top-right Quick
Settings, with a native GTK4/libadwaita companion for joining networks.

Original BSD-2-Clause code. Alpha, GNOME 47, 49 and 51.

![Airwave in GNOME Quick Settings](docs/images/quick-settings.png)

Real GNOME 47 rendering with synthetic network names in a FreeBSD test VM.

- Nearby networks, current connection, signal strength and saved networks.
- Select a network from Quick Settings; enter a password only when needed.
- WPA2 Personal and explicitly confirmed open networks. Enterprise, WEP, OWE,
  hidden SSIDs and WPA3-only provisioning are deliberately unsupported.
- Preserve existing supplicant configuration; store remembered profiles privately.
- Failed association/address renewal requests the prior network again.
  Recovery is best-effort, not a guarantee of restored Internet access.

## Install an alpha package

Native CircleCI artifacts contain the `.pkg`, matching source archive, hashes,
provenance and a real GTK rendering using synthetic networks. Validate on a
spare machine before installing on a working Wi-Fi laptop.

On **FreeBSD, as root**, after verifying the downloaded artifact checksum:

```sh
pkg add ./freebsd-airwave-0.1.0.a3.pkg
sysrc airwaved_enable=YES
# Optional if the interface is not wlan0:
sysrc airwaved_interface=wlan0
gdbus call --system --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ReloadConfig
service airwaved start
```

The existing wireless interface and `wpa_supplicant` must already be configured
through FreeBSD rc.conf. Its control socket must exist at
`/var/run/wpa_supplicant/wlan0` (or the chosen interface). The supplicant global
setting `ctrl_interface=/var/run/wpa_supplicant` enables this socket. Airwave
never changes rc.conf, loader tunables, network creation or the supplicant file.
The initial version assumes the host's normal DHCP configuration. Static IPv4,
IPv6-only hosts and changes to IPv6 network state require further validation.

As your **normal GNOME user**, enable the extension and open Quick Settings:

```sh
gnome-extensions enable airwave@denislemire.github.io
```

GNOME on Wayland may require logging out and back in to discover a newly
installed system extension. Save your work first. The app is also available in
the applications grid as **Airwave**, or with `airwave`.

## Build and validate

```sh
make PYTHON=python3.12 all test
# Disposable FreeBSD CI VM only: builds and installs/uninstalls a test package.
sh tools/ci-freebsd.sh
```

The CircleCI workflow targets Denis's **local CircleCI Server**, using its
`freebsd.medium` KubeVirt executor and `freebsd-15.1:current` image. It does not
publish packages to an existing repository or change laptop networking.
The ports overlay is a source-checkout development recipe, not a submitted port
or immutable release port. See [design and security](docs/design.md),
[prior art](docs/prior-art.md) and [validation](docs/validation.md).
