#!/bin/bash
# Installs Docker Engine from the official Docker apt repository on Debian (HOM-1899).
# Shared by ct/setup.sh of CT 108 bramka and CT 109 krytyczne; their utworz-ct.sh push it next to
# setup.sh. Runs as root inside the CT. Idempotent.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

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
