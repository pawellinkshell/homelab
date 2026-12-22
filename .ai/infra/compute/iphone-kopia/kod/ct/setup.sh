#!/bin/bash
# Prepares CT 201 iphone-kopia on the ASUS node `pbs` for nightly iPhone backups (HOM-120).
# Run as root inside the CT, from a copy of the ct/ directory. Idempotent; run it again after
# a change in ct/ (reinstalls the scripts and the usbmuxd unit, restarts usbmuxd).
# Pairing, encryption and the HA webhook are separate owner steps (README.md).
set -euo pipefail
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive

DATA=/srv/iphone   # bind mount of /mnt/datastore/wd12/iphone-kopia (WD12 on the ASUS)

echo "== data mount"
if ! mountpoint -q "$DATA"; then
    echo "BŁĄD: $DATA nie jest zamontowany (mp0 z WD12, README „Kontener”)." >&2
    exit 1
fi
install -d -m 0700 "$DATA/kopia" "$DATA/lockdown"
install -d -m 0700 /etc/iphone-kopia
# usbmuxd keeps pairing records in /var/lib/lockdown: keep them on WD12.
if [ ! -L /var/lib/lockdown ]; then
    if [ -d /var/lib/lockdown ]; then
        cp -an /var/lib/lockdown/. "$DATA/lockdown/"
        rm -rf /var/lib/lockdown
    fi
    ln -s "$DATA/lockdown" /var/lib/lockdown
fi

echo "== netmuxd out (HOM-1980: cable only, Debian usbmuxd on the same socket)"
if [ -e /etc/systemd/system/netmuxd.service ] || [ -e /usr/local/bin/netmuxd ]; then
    systemctl disable -q --now netmuxd.service 2>/dev/null || true
    rm -f /etc/systemd/system/netmuxd.service /usr/local/bin/netmuxd
    systemctl daemon-reload
fi

echo "== packages"
apt-get update -qq
# libimobiledevice-utils: idevicebackup2, idevice_id, ideviceinfo, idevicepair.
apt-get install -y -qq ca-certificates curl python3 python3-venv sqlite3 \
    libimobiledevice-utils usbmuxd >/dev/null
idevicebackup2 --version

echo "== scripts and units"
install -m 0755 iphone-kopia iphone-kopia-paruj iphone-kopia-sprawdz /usr/local/sbin/
install -m 0644 requirements-narzedzia.txt /etc/iphone-kopia/requirements-narzedzia.txt
# Same name as Debian's unit: /etc/systemd/system overrides /usr/lib/systemd/system.
install -m 0644 usbmuxd.service /etc/systemd/system/usbmuxd.service
systemctl daemon-reload
systemctl enable -q usbmuxd.service
systemctl restart usbmuxd.service
sleep 2
systemctl is-active usbmuxd.service

echo "== no inbound services (owner uses pct enter)"
systemctl disable -q --now ssh.service ssh.socket 2>/dev/null || true

echo "== check"
idevice_id -l || true
echo "setup done"
