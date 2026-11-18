#!/bin/bash
# Sets up CT 108 bramka (HOM-309): Docker Engine from its official apt repository, the gate files
# (/usr/local/lib/bramka), bramka.service, no ssh. Runs as root inside the CT; utworz-ct.sh pushes
# this directory to /root/bramka-setup. Idempotent. Never prints /etc/bramka/bramka.env.
set -euo pipefail
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive

echo "== packages"
apt-get update -qq
apt-get install -y -qq curl ca-certificates >/dev/null
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
chmod 0644 /etc/apt/keyrings/docker.asc
. /etc/os-release
cat > /etc/apt/sources.list.d/docker.sources <<SRC
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $VERSION_CODENAME
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
SRC
apt-get update -qq
apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin >/dev/null
install -m 0644 53bramka-docker /etc/apt/apt.conf.d/53bramka-docker
# Container logs: rotate (the gate's own access log rotates in Caddy).
if [ ! -s /etc/docker/daemon.json ]; then
  printf '{\n  "log-driver": "json-file",\n  "log-opts": {"max-size": "10m", "max-file": "3"}\n}\n' \
    > /etc/docker/daemon.json
  systemctl restart docker
fi
docker version --format 'docker {{.Server.Version}}'
docker compose version --short | sed 's/^/compose /'

echo "== no remote shell: agents get no account and no ssh here (HOM-309)"
systemctl disable --now ssh.service ssh.socket >/dev/null 2>&1 || true
systemctl mask ssh.service ssh.socket >/dev/null 2>&1 || true

echo "== files"
install -d -m 0755 /usr/local/lib/bramka
install -m 0644 docker-compose.yml /usr/local/lib/bramka/docker-compose.yml
install -m 0644 Caddyfile /usr/local/lib/bramka/Caddyfile
install -m 0644 ha_admin.py /usr/local/lib/bramka/ha_admin.py
install -m 0644 bramka.service /etc/systemd/system/bramka.service
install -d -m 0700 -o root -g root /etc/bramka
install -d -m 0750 -o 1000 -g 1000 /var/log/bramka   # Caddy runs as 1000 in its container
[ ! -e /etc/bramka/bramka.env ] || { chown root:root /etc/bramka/bramka.env; chmod 0600 /etc/bramka/bramka.env; }
systemctl daemon-reload
systemctl enable bramka.service >/dev/null 2>&1
echo "setup ok"
