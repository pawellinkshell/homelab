#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"

if ! command -v docker >/dev/null 2>&1; then
  echo "BŁĄD: Docker nie jest dostępny w tym środowisku." >&2
  exit 1
fi

if [[ ! -f ./docker-compose.yml || ! -f ./config/settings.yaml || ! -f ./config/services.yaml ]]; then
  echo "BŁĄD: brakuje plików Homepage. Uruchom skrypt z katalogu /opt/homepage." >&2
  exit 1
fi

docker compose config -q
docker compose pull homepage
docker compose up -d
docker compose ps

echo "Homepage wdrożony. Panel: http://192.168.51.26:3000"
