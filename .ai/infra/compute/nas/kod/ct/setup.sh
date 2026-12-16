#!/bin/bash
# Prepares CT 106 nas (HOM-281): Samba only. Run as root inside the CT from a copy of this
# directory (utworz-ct.sh does it). Idempotent. Samba passwords are a separate owner step
# (README.md, "Hasła"): this script never sets or prints one.
set -euo pipefail
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive
DATA=/srv/szybki
PEOPLE=(pawel wiktoria)

echo "== disk mounted (mp0)"
mountpoint -q "$DATA" || { echo "FAIL: $DATA is not a mount point (mp0 missing)"; exit 1; }

echo "== packages (Debian repo only)"
apt-get update -qq
apt-get install -y -qq samba smbclient nftables >/dev/null
smbd --version

echo "== no NetBIOS, no AD DC, no ssh"
systemctl disable -q --now nmbd.service 2>/dev/null || true
systemctl mask -q nmbd.service samba-ad-dc.service 2>/dev/null || true
systemctl disable -q --now ssh.service ssh.socket 2>/dev/null || true

echo "== firewall"
install -m 0644 nftables.conf /etc/nftables.conf
nft -c -f /etc/nftables.conf
systemctl enable -q nftables
systemctl restart nftables

echo "== accounts (no login shell, no home)"
getent group rodzina >/dev/null || groupadd --gid 2000 rodzina
uid=2001
for p in "${PEOPLE[@]}"; do
  id "$p" >/dev/null 2>&1 || useradd --uid "$uid" --gid rodzina --no-create-home \
      --home-dir /nonexistent --shell /usr/sbin/nologin "$p"
  uid=$((uid + 1))
done

echo "== share folders"
install -d -o root -g rodzina -m 2770 "$DATA/wspolne"
for p in "${PEOPLE[@]}"; do
  install -d -o "$p" -g rodzina -m 0700 "$DATA/prywatne-$p"
done

echo "== smb.conf"
install -m 0644 smb.conf /etc/samba/smb.conf
testparm -s --suppress-prompt /etc/samba/smb.conf >/dev/null
systemctl enable -q smbd
systemctl restart smbd

echo "== checks"
if ss -ltn | grep -q ':445 '; then echo "smbd listens on 445"; else echo "FAIL: smbd not listening on 445"; exit 1; fi
if ss -lun | grep -qE ':13[78] '; then echo "FAIL: NetBIOS ports open"; exit 1; fi
if smbclient -N -L //127.0.0.1 -m SMB3 >/dev/null 2>&1; then echo "FAIL: guest listing works"; exit 1; fi
echo "guest refused"
for p in "${PEOPLE[@]}"; do
  if pdbedit -L 2>/dev/null | grep -q "^$p:"; then echo "$p: Samba password set"
  else echo "$p: no Samba password yet (README.md, Hasła)"; fi
done
echo "setup done"
