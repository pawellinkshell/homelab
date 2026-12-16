#!/bin/bash
# Creates CT 106 nas (HOM-281) on pve and prepares it: Samba (ct/setup.sh) and security-only
# unattended-upgrades (.ai/infra/updates/unattended-upgrades/kod/install.sh). Run as root on pve from a copy of
# the repo with .ai/infra/compute/nas/kod and .ai/infra/updates/unattended-upgrades/kod (README.md, "Wdrożenie").
# Needs /mnt/szybki mounted (nas-dysk formatuj). Idempotent: an existing CT 106 is only set up.
set -euo pipefail
cd "$(dirname "$0")"

CTID=106
IP=192.168.51.23
MAC=BC:24:11:4E:A5:06          # fixed, so the router reservation can exist before the CT
TEMPLATE=local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst

echo "== before"
mountpoint -q /mnt/szybki || { echo "FAIL: /mnt/szybki not mounted (nas-dysk formatuj)"; exit 1; }
[ "$(findmnt -n -o FSTYPE /mnt/szybki)" = ext4 ] || { echo "FAIL: /mnt/szybki is not ext4"; exit 1; }
df -h /mnt/szybki | tail -n1
if ping -c1 -W1 "$IP" >/dev/null 2>&1 && ! pct status "$CTID" >/dev/null 2>&1; then
  echo "FAIL: $IP already answers, but CT $CTID does not exist"; exit 1
fi

if ! pct status "$CTID" >/dev/null 2>&1; then
  echo "== create CT $CTID"
  pveam list local | grep -q "${TEMPLATE#local:vztmpl/}" || { echo "FAIL: template $TEMPLATE missing"; exit 1; }
  pct create "$CTID" "$TEMPLATE" \
    --hostname nas --description "Dysk sieciowy: Samba (HOM-281)" \
    --unprivileged 1 --ostype debian --arch amd64 \
    --cores 2 --memory 1024 --swap 512 \
    --rootfs local-lvm:4 \
    --mp0 /mnt/szybki,mp=/srv/szybki,backup=0 \
    --net0 "name=eth0,bridge=vmbr0,hwaddr=$MAC,ip=$IP/24,gw=192.168.51.1,type=veth" \
    --nameserver "192.168.51.13 192.168.51.1" \
    --onboot 1 --start 1
  sleep 5
fi
pct status "$CTID" | grep -q running || pct start "$CTID"

echo "== Samba (ct/setup.sh)"
pct exec "$CTID" -- rm -rf /root/nas-setup
pct exec "$CTID" -- mkdir -p /root/nas-setup
for f in setup.sh smb.conf nftables.conf; do
  pct push "$CTID" "ct/$f" "/root/nas-setup/$f" --perms 0755
done
pct exec "$CTID" -- /root/nas-setup/setup.sh

echo "== unattended-upgrades"
../../../updates/unattended-upgrades/kod/install.sh "$CTID"  # .ai/infra is three levels up

echo "== after"
pct config "$CTID" | grep -E '^(hostname|mp0|net0|onboot|unprivileged):'
ping -c1 -W2 "$IP" >/dev/null && echo "$IP answers"
echo "done: set Samba passwords next (README.md, Hasła)"
