#!/bin/bash
# Creates CT 107 lab (HOM-230) on pve and sets it up: Caddy + homelab root CA (ct/setup.sh)
# and security-only unattended-upgrades (.ai/infra/updates/unattended-upgrades/kod/install.sh). Run as root on
# pve from a copy of the repo that holds .ai/infra/compute/lab/kod/ and .ai/infra/updates/unattended-upgrades/kod/
# (README.md, "Instalacja"). Idempotent: an existing CT 107 is only set up again; its CA stays.
set -euo pipefail
cd "$(dirname "$0")"

CTID=107
IP=192.168.51.24
MAC=BC:24:11:6C:07:24          # fixed, so the router reservation can exist before the CT
TEMPLATE=local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst

echo "== before"
if ping -c1 -W1 "$IP" >/dev/null 2>&1 && ! pct status "$CTID" >/dev/null 2>&1; then
  echo "FAIL: $IP already answers, but CT $CTID does not exist"; exit 1
fi

if ! pct status "$CTID" >/dev/null 2>&1; then
  echo "== create CT $CTID"
  pveam list local | grep -q "${TEMPLATE#local:vztmpl/}" || { echo "FAIL: template $TEMPLATE missing"; exit 1; }
  pct create "$CTID" "$TEMPLATE" \
    --hostname lab --description "Reverse proxy HTTPS + własne CA, lab.home (HOM-230)" \
    --unprivileged 1 --ostype debian --arch amd64 \
    --cores 1 --memory 512 --swap 256 \
    --rootfs local-lvm:4 \
    --net0 "name=eth0,bridge=vmbr0,hwaddr=$MAC,ip=$IP/24,gw=192.168.51.1,type=veth" \
    --nameserver "192.168.51.13 192.168.51.1" \
    --onboot 1 --start 1
  sleep 5
fi
pct status "$CTID" | grep -q running || pct start "$CTID"

echo "== Caddy and CA (ct/setup.sh)"
pct exec "$CTID" -- rm -rf /root/lab-setup
pct exec "$CTID" -- mkdir -p /root/lab-setup
pct push "$CTID" ct/setup.sh /root/lab-setup/setup.sh --perms 0755
pct push "$CTID" Caddyfile /root/lab-setup/Caddyfile --perms 0644
pct push "$CTID" 53lab-caddy /root/lab-setup/53lab-caddy --perms 0644
pct push "$CTID" strona/index.html /root/lab-setup/index.html --perms 0644
pct exec "$CTID" -- /root/lab-setup/setup.sh

echo "== unattended-upgrades"
../../../updates/unattended-upgrades/kod/install.sh "$CTID"  # .ai/infra is three levels up

echo "== after"
pct config "$CTID" | grep -E '^(hostname|net0|onboot|unprivileged):'
ping -c1 -W2 "$IP" >/dev/null && echo "$IP answers"
curl -s -o /dev/null -w 'http://%{remote_ip}/homelab-ca.crt -> %{http_code}\n' "http://$IP/homelab-ca.crt"
echo "done: install the root certificate on devices next (README.md, \"Certyfikat na urządzeniach\")"
