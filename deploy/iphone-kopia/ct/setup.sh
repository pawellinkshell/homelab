#!/bin/bash
# Prepares CT 201 iphone-kopia on the ASUS node `pbs` for nightly iPhone backups (HOM-120).
# Run as root inside the CT, from a copy of the ct/ directory. Idempotent; run it again after
# a Renovate PR bumps NETMUXD_VERSION (installs the new binary, restarts netmuxd).
# Pairing, encryption and the HA webhook are separate owner steps (README.md).
set -euo pipefail
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive

# renovate: datasource=github-releases depName=jkcoxson/netmuxd
NETMUXD_VERSION=v0.4.3
DATA=/srv/iphone   # bind mount of /mnt/datastore/wd12/iphone-kopia (WD12 on the ASUS)

echo "== data mount"
if ! mountpoint -q "$DATA"; then
    echo "BŁĄD: $DATA nie jest zamontowany (mp0 z WD12, README „Kontener”)." >&2
    exit 1
fi
install -d -m 0700 "$DATA/kopia" "$DATA/lockdown"
install -d -m 0700 /etc/iphone-kopia
# Tools that read pairing records from disk (pymobiledevice3 fallback) look in /var/lib/lockdown.
if [ ! -L /var/lib/lockdown ]; then
    if [ -d /var/lib/lockdown ]; then
        cp -an /var/lib/lockdown/. "$DATA/lockdown/"
        rm -rf /var/lib/lockdown
    fi
    ln -s "$DATA/lockdown" /var/lib/lockdown
fi

echo "== packages"
apt-get update -qq
# libimobiledevice-utils: idevicebackup2, idevice_id, ideviceinfo. No Debian usbmuxd: netmuxd
# serves both USB and Wi-Fi (mDNS) on the same /var/run/usbmuxd socket.
apt-get install -y -qq ca-certificates curl jq python3 python3-venv sqlite3 \
    libimobiledevice-utils >/dev/null
if dpkg -s usbmuxd >/dev/null 2>&1; then
    systemctl disable -q --now usbmuxd.service 2>/dev/null || true
fi
idevicebackup2 --version

echo "== netmuxd $NETMUXD_VERSION"
have=$(/usr/local/bin/netmuxd --about 2>/dev/null | grep -o '[0-9]\+\.[0-9]\+\.[0-9]\+' | head -n1 || true)
if [ "v$have" != "$NETMUXD_VERSION" ]; then
    asset=netmuxd-x86_64-unknown-linux-gnu.tar.gz
    rel=$(curl -fsSL "https://api.github.com/repos/jkcoxson/netmuxd/releases/tags/$NETMUXD_VERSION")
    sha=$(jq -r --arg a "$asset" '.assets[] | select(.name == $a) | .digest' <<<"$rel")
    sha=${sha#sha256:}
    [[ "$sha" =~ ^[0-9a-f]{64}$ ]] || { echo "BŁĄD: brak sumy SHA-256 $asset w wydaniu." >&2; exit 1; }
    tmp=$(mktemp -d)
    curl -fsSL -o "$tmp/$asset" "https://github.com/jkcoxson/netmuxd/releases/download/$NETMUXD_VERSION/$asset"
    echo "$sha  $tmp/$asset" | sha256sum -c -
    tar -xzf "$tmp/$asset" -C "$tmp"
    install -m 0755 "$(find "$tmp" -type f -name netmuxd | head -n1)" /usr/local/bin/netmuxd
    rm -rf "$tmp"
fi
/usr/local/bin/netmuxd --about

echo "== scripts and units"
install -m 0755 iphone-kopia iphone-kopia-paruj iphone-kopia-sprawdz /usr/local/sbin/
install -m 0644 requirements-narzedzia.txt /etc/iphone-kopia/requirements-narzedzia.txt
install -m 0644 netmuxd.service /etc/systemd/system/netmuxd.service
systemctl daemon-reload
systemctl enable -q netmuxd.service
systemctl restart netmuxd.service
sleep 2
systemctl is-active netmuxd.service

echo "== no inbound services (owner uses pct enter)"
systemctl disable -q --now ssh.service ssh.socket 2>/dev/null || true

echo "== check"
idevice_id -l || true
idevice_id -n || true
echo "setup done"
