#!/bin/bash
# Sets up CT 109 krytyczne (HOM-359): Docker Engine from its official apt repository, log rotation,
# account `claude` (group docker, key from CT 103 only, like CT 101) and key-only ssh.
# Runs as root inside the CT; utworz-ct.sh pushes this directory to /root/krytyczne-setup.
# Idempotent. No app stack is started here (stage 2+ moves them with app-deploy).
set -euo pipefail
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive

echo "== packages"
apt-get update -qq
apt-get install -y -qq curl ca-certificates openssh-server >/dev/null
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
install -m 0644 53krytyczne-docker /etc/apt/apt.conf.d/53krytyczne-docker
# Container logs: rotate. live-restore (HOM-367): the nightly Docker update restarts dockerd
# without stopping the containers (panel, login). Both options reload with SIGHUP, no restart.
DAEMON_JSON='{
  "log-driver": "json-file",
  "log-opts": {"max-size": "10m", "max-file": "3"},
  "live-restore": true
}'
if [ "$(cat /etc/docker/daemon.json 2>/dev/null)" != "$DAEMON_JSON" ]; then
  printf '%s\n' "$DAEMON_JSON" > /etc/docker/daemon.json
  systemctl reload docker
fi
docker info --format 'live-restore {{.LiveRestoreEnabled}}'
systemctl enable docker.service >/dev/null 2>&1
docker version --format 'docker {{.Server.Version}}'
docker compose version --short | sed 's/^/compose /'

echo "== agent account claude (group docker, key only from CT 103, like CT 101)"
id claude >/dev/null 2>&1 || useradd --create-home --shell /bin/bash claude
usermod -aG docker claude
install -d -m 0700 -o claude -g claude /home/claude/.ssh
install -m 0600 -o claude -g claude claude.pub /home/claude/.ssh/authorized_keys

echo "== ssh: keys only, no root login"
install -d -m 0755 /etc/ssh/sshd_config.d
printf '%s\n' '# HOM-359: key login only, no root.' 'PasswordAuthentication no' \
  'KbdInteractiveAuthentication no' 'PermitRootLogin no' > /etc/ssh/sshd_config.d/50-homelab.conf
systemctl unmask ssh.service >/dev/null 2>&1 || true
systemctl enable ssh.service >/dev/null 2>&1
systemctl restart ssh.service
sshd -T | grep -E '^(passwordauthentication|permitrootlogin) '
echo "setup ok"
