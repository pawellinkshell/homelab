#!/bin/sh
# Instaluje unattended-upgrades (tylko security, bez restartu) w kontenerach LXC (HOM-43).
# Uruchamiać na pve jako root, z katalogu z plikami: ./install.sh 101 102 103
set -eu
cd "$(dirname "$0")"
[ $# -gt 0 ] || set -- 101 102 103
for ct in "$@"; do
  echo "== CT $ct"
  pct exec "$ct" -- sh -c 'DEBIAN_FRONTEND=noninteractive apt-get install -y -qq unattended-upgrades >/dev/null'
  pct push "$ct" 20auto-upgrades /etc/apt/apt.conf.d/20auto-upgrades --perms 0644
  pct push "$ct" 52homelab-unattended-upgrades /etc/apt/apt.conf.d/52homelab-unattended-upgrades --perms 0644
  pct exec "$ct" -- mkdir -p /etc/systemd/system/apt-daily.timer.d /etc/systemd/system/apt-daily-upgrade.timer.d
  pct push "$ct" apt-daily.timer.conf /etc/systemd/system/apt-daily.timer.d/homelab.conf --perms 0644
  pct push "$ct" apt-daily-upgrade.timer.conf /etc/systemd/system/apt-daily-upgrade.timer.d/homelab.conf --perms 0644
  pct exec "$ct" -- sh -c 'systemctl daemon-reload
    systemctl enable --now apt-daily.timer apt-daily-upgrade.timer >/dev/null
    systemctl restart apt-daily.timer apt-daily-upgrade.timer
    systemctl list-timers apt-daily.timer apt-daily-upgrade.timer --no-pager | sed -n 2,3p
    apt-config dump | grep -E "Origins-Pattern|Automatic-Reboot \"|Periodic::Unattended"'
done
