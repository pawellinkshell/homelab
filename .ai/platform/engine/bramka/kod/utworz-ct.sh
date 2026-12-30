#!/bin/bash
# Creates CT 108 bramka (HOM-309) on pve and moves the agent read-only gate into it: Docker
# (ct/setup.sh), the gate files, the credentials and security-only unattended-upgrades. Run as
# root on pve from a copy of the repo that holds .ai/platform/engine/bramka/kod/ and .ai/infra/updates/unattended-upgrades/kod/
# (README.md, "Instalacja"). Idempotent: an existing CT 108 is only set up again; an existing
# /etc/bramka/bramka.env is kept. Secrets go host-side from CT 101 to CT 108 and are never printed.
set -euo pipefail
cd "$(dirname "$0")"

CTID=108
IP=192.168.51.25
MAC=BC:24:11:6C:08:25          # fixed, so the router reservation can exist before the CT
TEMPLATE=local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst
ENV=/etc/bramka/bramka.env
OLD_ENV=/opt/bramka/.env       # the gate in CT 101 before HOM-309

echo "== before"
if ping -c1 -W1 "$IP" >/dev/null 2>&1 && ! pct status "$CTID" >/dev/null 2>&1; then
  echo "FAIL: $IP already answers, but CT $CTID does not exist"; exit 1
fi

if ! pct status "$CTID" >/dev/null 2>&1; then
  echo "== create CT $CTID"
  pveam list local | grep -q "${TEMPLATE#local:vztmpl/}" || { echo "FAIL: template $TEMPLATE missing"; exit 1; }
  # 2 GiB: Chromium of the agent browser has a 1.5 GiB limit, Caddy ~50 MiB.
  pct create "$CTID" "$TEMPLATE" \
    --hostname bramka --description "Bramka podglądu dla agentów: Caddy + przeglądarka, bez konta agenta (HOM-309)" \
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

echo "== Docker and gate files (ct/setup.sh)"
pct exec "$CTID" -- rm -rf /root/bramka-setup
pct exec "$CTID" -- mkdir -p /root/bramka-setup
pct push "$CTID" ct/setup.sh /root/bramka-setup/setup.sh --perms 0755
pct push "$CTID" ../../../../infra/compute/docker/kod/instaluj-docker-apt.sh /root/bramka-setup/instaluj-docker-apt.sh --perms 0755
for f in docker-compose.yml Caddyfile zdrowie.caddy strony.caddy ha_admin.py bramka.service 53bramka-docker; do
  pct push "$CTID" "$f" "/root/bramka-setup/$f" --perms 0644
done
pct exec "$CTID" -- /root/bramka-setup/setup.sh
pct exec "$CTID" -- rm -rf /root/bramka-setup

echo "== credentials ($ENV, root 0600, values never printed)"
if pct exec "$CTID" -- test -s "$ENV"; then
  echo "kept: $ENV exists"
elif pct exec 101 -- test -s "$OLD_ENV" 2>/dev/null; then
  pct exec 101 -- cat "$OLD_ENV" \
    | pct exec "$CTID" -- sh -c "umask 077; cat > $ENV.tmp && mv $ENV.tmp $ENV"
  echo "copied from CT 101 $OLD_ENV"
else
  echo "FAIL: no $ENV and no CT 101 $OLD_ENV; write it (README.md, \"Dane logowania\"), then rerun"; exit 1
fi
pct exec "$CTID" -- sh -c "chown root:root $ENV && chmod 0600 $ENV && stat -c '%a %U %n' $ENV"
pct exec "$CTID" -- awk -F= '/^[A-Z_]+=/ {print $1, (length($2) ? "set" : "empty")}' "$ENV"

echo "== start bramka.service (pulls the images on first start)"
pct exec "$CTID" -- systemctl restart bramka.service
pct exec "$CTID" -- systemctl is-active bramka.service

echo "== unattended-upgrades"
../../../../infra/updates/unattended-upgrades/kod/install.sh "$CTID"

echo "== after"
pct config "$CTID" | grep -E '^(hostname|net0|onboot|unprivileged|features):'
pct exec "$CTID" -- docker ps --format '{{.Names}} {{.Status}}'
curl -s -m 5 -o /dev/null -w "http://$IP:8200/zdrowie -> %{http_code}\n" "http://$IP:8200/zdrowie"
echo "done: agent runs smoke bramka + e2e from CT 103 next (README.md, \"Instalacja\" step 3)"
