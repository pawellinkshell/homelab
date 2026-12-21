#!/bin/bash
# Creates CT 110 langfuse (HOM-519) on pve: Debian 13, Docker and account `claude` (the same
# ../../krytyczne/kod/ct/setup.sh as CT 109), security-only unattended-upgrades, empty /opt/langfuse
# for uid 1000 and langfuse.env with random internal passwords (600, never printed). Run as root
# on pve from a copy of the repo that holds .ai/infra/compute/langfuse/kod/, .ai/infra/compute/krytyczne/kod/ and
# .ai/infra/updates/unattended-upgrades/kod (README.md, "Instalacja"). Idempotent: an existing CT is only set up again and an existing
# langfuse.env is kept. Starts no stack: the agent runs `ssh pve-op app-deploy langfuse` next.
set -euo pipefail
cd "$(dirname "$0")"

CTID=110
IP=192.168.51.27
MAC=BC:24:11:6C:10:27          # fixed, the router reservation (langfuse.home) uses it
TEMPLATE=local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst
ENVF=/opt/langfuse/langfuse.env

echo "== before"
if ping -c1 -W1 "$IP" >/dev/null 2>&1 && ! pct status "$CTID" >/dev/null 2>&1; then
  echo "FAIL: $IP already answers, but CT $CTID does not exist"; exit 1
fi
pvesm status --storage local-lvm | tail -n +2
free -g | sed -n 1,2p

if ! pct status "$CTID" >/dev/null 2>&1; then
  echo "== create CT $CTID"
  pveam list local | grep -q "${TEMPLATE#local:vztmpl/}" || { echo "FAIL: template $TEMPLATE missing"; exit 1; }
  # 4 GiB + 1 GiB swap: ClickHouse 1.5 GiB, web and worker 768 MiB each, Postgres, MinIO, Redis
  # (mem_limit in docker-compose.yml, ~3.7 GiB). 32 GB disk: images ~3 GB, the rest for traces.
  pct create "$CTID" "$TEMPLATE" \
    --hostname langfuse \
    --description "Langfuse: ślady pracy agentów LLM, tylko LAN (HOM-519)" \
    --unprivileged 1 --features nesting=1,keyctl=1 --ostype debian --arch amd64 \
    --cores 2 --memory 4096 --swap 1024 \
    --rootfs local-lvm:32 \
    --net0 "name=eth0,bridge=vmbr0,hwaddr=$MAC,ip=$IP/24,gw=192.168.51.1,type=veth" \
    --nameserver "192.168.51.13 192.168.51.1" \
    --tags docker \
    --onboot 1 --start 1
  sleep 5
fi
pct status "$CTID" | grep -q running || pct start "$CTID"

echo "== Docker, account claude, ssh (krytyczne/kod/ct/setup.sh)"
pct exec "$CTID" -- rm -rf /root/langfuse-setup
pct exec "$CTID" -- mkdir -p /root/langfuse-setup
pct push "$CTID" ../../krytyczne/kod/ct/setup.sh /root/langfuse-setup/setup.sh --perms 0755
pct push "$CTID" ../../docker/kod/instaluj-docker-apt.sh /root/langfuse-setup/instaluj-docker-apt.sh --perms 0755
pct push "$CTID" ../../krytyczne/kod/ct/claude.pub /root/langfuse-setup/claude.pub --perms 0644
pct push "$CTID" ../../krytyczne/kod/53krytyczne-docker /root/langfuse-setup/53krytyczne-docker --perms 0644
pct exec "$CTID" -- /root/langfuse-setup/setup.sh
pct exec "$CTID" -- rm -rf /root/langfuse-setup

echo "== unattended-upgrades"
../../../updates/unattended-upgrades/kod/install.sh "$CTID"  # ../../../ = .ai/infra

echo "== /opt/langfuse and langfuse.env (random values, not printed)"
pct exec "$CTID" -- install -d -m 0755 -o 1000 -g 1000 /opt/langfuse
if pct exec "$CTID" -- test -s "$ENVF"; then
  echo "langfuse.env exists, kept"
else
  pct exec "$CTID" -- bash -c '
    set -euo pipefail
    umask 077
    r() { openssl rand -hex "$1"; }
    PG=$(r 24); CH=$(r 24); MI=$(r 24); RE=$(r 24)
    {
      echo "# HOM-519: made by utworz-ct.sh on $(date -I). Secrets: never commit, never print."
      echo "POSTGRES_PASSWORD=$PG"
      echo "DATABASE_URL=postgresql://postgres:$PG@postgres:5432/postgres"
      echo "CLICKHOUSE_PASSWORD=$CH"
      echo "MINIO_ROOT_PASSWORD=$MI"
      echo "LANGFUSE_S3_EVENT_UPLOAD_SECRET_ACCESS_KEY=$MI"
      echo "LANGFUSE_S3_MEDIA_UPLOAD_SECRET_ACCESS_KEY=$MI"
      echo "REDIS_AUTH=$RE"
      echo "SALT=$(r 32)"
      echo "ENCRYPTION_KEY=$(r 32)"
      echo "NEXTAUTH_SECRET=$(r 32)"
      echo "LANGFUSE_INIT_ORG_ID=homelab"
      echo "LANGFUSE_INIT_ORG_NAME=Homelab"
      echo "LANGFUSE_INIT_PROJECT_ID=agenci"
      echo "LANGFUSE_INIT_PROJECT_NAME=Agenci"
      echo "LANGFUSE_INIT_PROJECT_PUBLIC_KEY=pk-lf-ct103-$(r 8)"
      echo "LANGFUSE_INIT_PROJECT_SECRET_KEY=sk-lf-ct103-$(r 16)"
      echo "LANGFUSE_INIT_USER_EMAIL=wlasciciel@homelab.local"
      echo "LANGFUSE_INIT_USER_NAME=Właściciel"
      echo "LANGFUSE_INIT_USER_PASSWORD=$(r 12)"
    } > /opt/langfuse/langfuse.env
    chown 1000:1000 /opt/langfuse/langfuse.env
    chmod 0600 /opt/langfuse/langfuse.env'
  echo "langfuse.env created"
fi

echo "== after"
pct config "$CTID" | grep -E '^(hostname|cores|memory|swap|rootfs|net0|onboot|unprivileged|features):'
pct exec "$CTID" -- systemctl is-active docker.service ssh.service
pct exec "$CTID" -- id claude
pct exec "$CTID" -- stat -c '%U %a %n' /opt/langfuse "$ENVF"
pct exec "$CTID" -- grep -c '=' "$ENVF"
pct exec "$CTID" -- ping -c1 -W2 192.168.51.1 >/dev/null && echo "gateway OK" || echo "WARN: no ping to the gateway"
echo "== host key for CT 103 known_hosts (alias langfuse)"
pct exec "$CTID" -- cat /etc/ssh/ssh_host_ed25519_key.pub | awk -v ip="$IP" '{print "langfuse,langfuse.home," ip, $1, $2}'
echo "done: agent runs 'ssh pve-op app-deploy langfuse' next (README.md, \"Instalacja\")"
