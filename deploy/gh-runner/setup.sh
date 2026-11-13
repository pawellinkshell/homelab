#!/bin/bash
# Prepares CT 105 gh-runner for a self-hosted GitHub Actions runner (HOM-212).
# Run as root inside the CT, from a copy of this directory. Idempotent.
# Registration is a separate step for the owner (README.md, "Rejestracja").
set -euo pipefail
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive

echo "== packages"
apt-get update -qq
apt-get install -y -qq ca-certificates curl git jq python3 python3-venv nftables \
    docker-cli docker-compose gh libkrb5-3 zlib1g >/dev/null
icu=$(apt-cache search --names-only '^libicu[0-9]+$' | awk '{print $1}' | sort -V | tail -n1)
apt-get install -y -qq "$icu" >/dev/null
docker compose version

echo "== firewall"
install -m 0644 nftables.conf /etc/nftables.conf
nft -c -f /etc/nftables.conf
systemctl enable -q nftables
systemctl restart nftables
nft list ruleset | grep -c reject

echo "== no inbound services (owner uses pct enter)"
systemctl disable -q --now ssh.service ssh.socket 2>/dev/null || true

echo "== runner account"
id runner >/dev/null 2>&1 || useradd --create-home --shell /bin/bash runner

echo "== runner files"
dir=/home/runner/actions-runner
if [ ! -x "$dir/config.sh" ]; then
    rel=$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest)
    ver=$(jq -r .tag_name <<<"$rel"); ver=${ver#v}
    sha=$(jq -r .body <<<"$rel" | grep -o '<!-- BEGIN SHA linux-x64 -->[0-9a-f]\{64\}' | grep -o '[0-9a-f]\{64\}$')
    tgz="actions-runner-linux-x64-$ver.tar.gz"
    tmp=$(mktemp -d)
    curl -fsSL -o "$tmp/$tgz" "https://github.com/actions/runner/releases/download/v$ver/$tgz"
    echo "$sha  $tmp/$tgz" | sha256sum -c -
    install -d -o runner -g runner "$dir"
    tar -xzf "$tmp/$tgz" -C "$dir"
    chown -R runner:runner "$dir"
    rm -rf "$tmp"
fi
runuser -u runner -- "$dir/bin/Runner.Listener" --version

echo "== LAN blocked, internet open (as runner)"
if runuser -u runner -- curl -s -m 5 -o /dev/null http://192.168.51.12:3000; then
    echo "FAIL: runner reaches CT 101"; exit 1
fi
runuser -u runner -- curl -fsS -m 10 -o /dev/null https://api.github.com && echo "github OK"
getent hosts github.com >/dev/null && echo "DNS OK"
echo "setup done"
