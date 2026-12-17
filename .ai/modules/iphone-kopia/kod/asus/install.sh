#!/bin/bash
# Installs the ASUS host side of the iPhone backup (HOM-120). Run as root on the ASUS `pbs`
# from a copy of this directory. Idempotent. Does not touch the power-off key: switching its
# forced command to asus-poweroff-po-iphone is a separate owner step (README „Wyłączanie ASUS-a”).
set -euo pipefail
cd "$(dirname "$0")"

mountpoint -q /mnt/datastore/wd12 || { echo "BŁĄD: WD12 nie jest zamontowany." >&2; exit 1; }
install -d -m 0700 /mnt/datastore/wd12/iphone-kopia
install -m 0700 iphone-kopia-noc asus-poweroff-po-iphone /usr/local/sbin/
install -m 0644 iphone-kopia-noc.service iphone-kopia-noc.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q --now iphone-kopia-noc.timer
systemctl list-timers iphone-kopia-noc.timer --no-pager | sed -n 2p
if [ ! -s /etc/proxmox-backup/iphone-kopia.env ]; then
    echo "UWAGA: brak /etc/proxmox-backup/iphone-kopia.env (README „Historia w PBS”)."
fi
echo "install done"
