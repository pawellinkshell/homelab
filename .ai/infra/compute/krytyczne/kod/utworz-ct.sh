#!/bin/bash
# Creates CT 109 krytyczne (HOM-359, stage 1) on pve: Debian 13, Docker (ct/setup.sh), account
# `claude` for the agent in CT 103 and security-only unattended-upgrades. Run as root on pve from a
# copy of the repo that holds .ai/infra/compute/krytyczne/kod/ and .ai/infra/updates/unattended-upgrades/kod/ (README.md,
# "Instalacja"). Idempotent: an existing CT 109 is only set up again. Starts no app stack: panel,
# login and vault move in later stages with `pve-op app-deploy` ("ct": "109").
set -euo pipefail
cd "$(dirname "$0")"

CTID=109
IP=192.168.51.26
MAC=BC:24:11:6C:09:26          # fixed, the router reservation (krytyczne.home) exists before the CT
TEMPLATE=local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst

echo "== before"
if ping -c1 -W1 "$IP" >/dev/null 2>&1 && ! pct status "$CTID" >/dev/null 2>&1; then
  echo "FAIL: $IP already answers, but CT $CTID does not exist"; exit 1
fi
pvesm status --storage local-lvm | tail -n +2

if ! pct status "$CTID" >/dev/null 2>&1; then
  echo "== create CT $CTID"
  pveam list local | grep -q "${TEMPLATE#local:vztmpl/}" || { echo "FAIL: template $TEMPLATE missing"; exit 1; }
  # 2 GiB + 512 swap: Homepage, hoststats, Gatus, Beszel, Pocket ID, oauth2-proxy, Vaultwarden
  # (~1 GiB today in CT 101) plus room for the metrics store of HOM-360. 16 GB disk for images + data.
  pct create "$CTID" "$TEMPLATE" \
    --hostname krytyczne \
    --description "Usługi krytyczne: panel, logowanie i sejf, niezależne od CT 101 (HOM-359)" \
    --unprivileged 1 --features nesting=1,keyctl=1 --ostype debian --arch amd64 \
    --cores 2 --memory 2048 --swap 512 \
    --rootfs local-lvm:16 \
    --net0 "name=eth0,bridge=vmbr0,hwaddr=$MAC,ip=$IP/24,gw=192.168.51.1,type=veth" \
    --nameserver "192.168.51.13 192.168.51.1" \
    --tags docker \
    --onboot 1 --start 1
  sleep 5
fi
pct status "$CTID" | grep -q running || pct start "$CTID"

echo "== Docker, account claude, ssh (ct/setup.sh)"
pct exec "$CTID" -- rm -rf /root/krytyczne-setup
pct exec "$CTID" -- mkdir -p /root/krytyczne-setup
pct push "$CTID" ct/setup.sh /root/krytyczne-setup/setup.sh --perms 0755
pct push "$CTID" ../../docker/kod/instaluj-docker-apt.sh /root/krytyczne-setup/instaluj-docker-apt.sh --perms 0755
pct push "$CTID" ct/claude.pub /root/krytyczne-setup/claude.pub --perms 0644
pct push "$CTID" 53krytyczne-docker /root/krytyczne-setup/53krytyczne-docker --perms 0644
pct exec "$CTID" -- /root/krytyczne-setup/setup.sh
pct exec "$CTID" -- rm -rf /root/krytyczne-setup

echo "== panel :3000 only from Caddy and the gate (ct/panel-3000.service, HOM-621)"
pct push "$CTID" ct/panel-3000.service /etc/systemd/system/panel-3000.service --perms 0644
pct exec "$CTID" -- systemctl daemon-reload
pct exec "$CTID" -- systemctl enable panel-3000.service >/dev/null 2>&1
pct exec "$CTID" -- systemctl restart panel-3000.service
pct exec "$CTID" -- sh -c "iptables -S DOCKER-USER; iptables -S PANEL-3000"

echo "== unattended-upgrades"
../../../updates/unattended-upgrades/kod/install.sh "$CTID"  # ../../../ = .ai/infra

echo "== after"
pct config "$CTID" | grep -E '^(hostname|cores|memory|swap|rootfs|net0|onboot|unprivileged|features):'
pct exec "$CTID" -- systemctl is-active docker.service ssh.service
pct exec "$CTID" -- id claude
pct exec "$CTID" -- getent hosts krytyczne.home || echo "WARN: krytyczne.home does not resolve in the CT"
pct exec "$CTID" -- ping -c1 -W2 192.168.51.1 >/dev/null && echo "gateway OK" || echo "WARN: no ping to the gateway"
echo "== host key for CT 103 known_hosts (alias krytyczne)"
pct exec "$CTID" -- cat /etc/ssh/ssh_host_ed25519_key.pub | awk -v ip="$IP" '{print "krytyczne,krytyczne.home," ip, $1, $2}'
echo "done: agent checks 'ssh krytyczne true' from CT 103 next (README.md, \"Instalacja\" step 2)"
