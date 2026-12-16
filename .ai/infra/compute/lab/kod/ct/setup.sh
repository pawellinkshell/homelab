#!/bin/bash
# Sets up CT 107 lab (HOM-230): Caddy from its official apt repository, the homelab root CA,
# the Caddyfile and the start page. Runs as root inside the CT; utworz-ct.sh pushes this
# directory to /root/lab-setup. Idempotent: an existing CA is never replaced.
set -euo pipefail
cd "$(dirname "$0")"

CA_DIR=/etc/caddy/ca
PUB_DIR=/etc/caddy/lab
export DEBIAN_FRONTEND=noninteractive

echo "== packages"
apt-get update -qq
apt-get install -y -qq curl gnupg openssl ca-certificates debian-keyring debian-archive-keyring \
  apt-transport-https >/dev/null
if [ ! -s /usr/share/keyrings/caddy-stable-archive-keyring.gpg ]; then
  curl -fsSL https://dl.cloudsmith.io/public/caddy/stable/gpg.key \
    | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
fi
curl -fsSL https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt \
  -o /etc/apt/sources.list.d/caddy-stable.list
apt-get update -qq
apt-get install -y -qq caddy >/dev/null
caddy version

echo "== root CA"
install -d -m 0750 -o root -g caddy "$CA_DIR"
if [ -s "$CA_DIR/root.key" ]; then
  echo "kept: $CA_DIR/root.key exists"
else
  # 10 years; may sign only names under `home` and addresses in 192.168.51.0/24, so a stolen
  # key cannot impersonate any other site on devices that trust it.
  (umask 077 && openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -sha256 -nodes \
    -keyout "$CA_DIR/root.key" -out "$CA_DIR/root.crt" -days 3650 \
    -subj "/O=Homelab/CN=Homelab CA (lab.home)" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:1" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -addext "nameConstraints=critical,permitted;DNS:home,permitted;IP:192.168.51.0/255.255.255.0" \
    2>/dev/null)
  echo "created: $CA_DIR/root.crt"
fi
chown root:caddy "$CA_DIR/root.key" "$CA_DIR/root.crt"
chmod 0640 "$CA_DIR/root.key"
chmod 0644 "$CA_DIR/root.crt"

echo "== files"
install -d -m 0755 "$PUB_DIR"
install -m 0644 "$CA_DIR/root.crt" "$PUB_DIR/homelab-ca.crt"
install -m 0644 index.html "$PUB_DIR/index.html"
install -m 0644 53lab-caddy /etc/apt/apt.conf.d/53lab-caddy
[ -f /etc/caddy/Caddyfile.dist ] || cp -p /etc/caddy/Caddyfile /etc/caddy/Caddyfile.dist
install -m 0644 Caddyfile /etc/caddy/Caddyfile
runuser -u caddy -- env HOME=/var/lib/caddy caddy validate --config /etc/caddy/Caddyfile \
  --adapter caddyfile >/dev/null
systemctl enable caddy >/dev/null 2>&1
systemctl restart caddy
sleep 3

echo "== check"
systemctl is-active caddy
code=$(curl -s -o /dev/null -w '%{http_code}' --cacert "$CA_DIR/root.crt" \
  --resolve lab.home:443:127.0.0.1 https://lab.home/)
echo "https://lab.home/ -> $code (trusted by the new root)"
[ "$code" = 200 ]
code=$(curl -s -o /dev/null -w '%{http_code}' --resolve lab.home:80:127.0.0.1 \
  http://lab.home/homelab-ca.crt)
echo "http://lab.home/homelab-ca.crt -> $code"
[ "$code" = 200 ]
openssl x509 -in "$CA_DIR/root.crt" -noout -subject -enddate -fingerprint -sha256
apt-config dump | grep -F 'site=dl.cloudsmith.io' || { echo "FAIL: Caddy not in unattended-upgrades"; exit 1; }
echo "done"
