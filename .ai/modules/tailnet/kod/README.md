# Tailnet: adresy HTTPS dla aplikacji bez własnego sidecara

Pięć węzłów Tailscale w CT 101 (`/opt/tailnet`), które dają aplikacjom adres `https://<nazwa>.tail5ef6d5.ts.net` ([HOM-296](https://linear.app/pawel-linkshell-homelab/issue/HOM-296)). Każdy węzeł to osobny kontener `tailscale/tailscale` z Tailscale Serve: przyjmuje HTTPS w tailnecie i przekazuje ruch na adres aplikacji w LAN. Aplikacje nie wiedzą o tych węzłach i działają w domu tak samo jak wcześniej, także gdy węzeł jest wylogowany.

| Kontener | Adres | Kieruje na | Aplikacja |
|---|---|---|---|
| `zdjecia` | [https://immich.tail5ef6d5.ts.net](https://immich.tail5ef6d5.ts.net) | `http://192.168.51.12:2283` | Immich |
| `ha` | [https://ha.tail5ef6d5.ts.net](https://ha.tail5ef6d5.ts.net) | `http://192.168.51.11:80` | Home Assistant (VM 100) |
| `pliki` | [https://pliki.tail5ef6d5.ts.net](https://pliki.tail5ef6d5.ts.net) | `http://192.168.51.12:8090` | FileBrowser Quantum |
| `status` | [https://status.tail5ef6d5.ts.net](https://status.tail5ef6d5.ts.net) | `http://192.168.51.26:8170` | Gatus w CT 109 (dostępność usług) |
| `kontenery` | [https://kontenery.tail5ef6d5.ts.net](https://kontenery.tail5ef6d5.ts.net) | `http://192.168.51.26:8160` | Beszel w CT 109 (kontenery CT 101) |

Kontener nazywa się jak jego adres. Wyjątek to `zdjecia`: nazwę `immich` bierze z oferty modułu Immich (`TS_HOSTNAME` w wygenerowanym `nazwa.conf`).

Tylko tailnet, bez Funnel. Pozostałe aplikacje (Homepage, Proxmox, PBS, router, AdGuard, `lab.home`, wizjer, Immich Power Tools) zostają przy trasie podsieci `pve`; uzasadnienie w HOM-296. Homepage nie dostał nazwy, bo strona HTTPS nie może osadzać wykresów z `http://192.168.51.26:8080`.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/tailnet` |
| Pliki | [`docker-compose.yml`](docker-compose.yml); `ts-config/<kontener>/serve.json` rysuje [`render.py`](render.py) z powiązań w `module.yaml` (HOM-2144), wynik jest w `.ai/domains/_spiecie/tailnet/` i nie poprawia się go ręcznie |
| Stan | `/opt/tailnet/ts-state/<kontener>` na dysku CT 101, w nocnym `vzdump` |
| Sekret | `/opt/tailnet/.env` (600): `TS_AUTHKEY`; wzór w [`.env.example`](.env.example) |
| Aktualizacje | Obraz Tailscale: Renovate (PR do zatwierdzenia) i WUD; system CT 101: `unattended-upgrades` |
| Wdrożenie | `ssh pve-op app-deploy tailnet` |

## Logowanie węzłów (Ty, raz)

Węzły logują się jednym tagowanym kluczem (`tag:usluga`). Tagowane węzły nie wygasają, więc nie trzeba wyłączać wygasania klucza dla każdego z osobna. Klucz jest potrzebny tylko przy pierwszym logowaniu (`TS_AUTH_ONCE`); potem możesz go usunąć w panelu.

1. Tag w ACL tailnetu: [https://login.tailscale.com/admin/acls/file](https://login.tailscale.com/admin/acls/file) → w `tagOwners` dopisz `"tag:usluga": ["autogroup:admin"]`. Jeśli plik ma własne reguły dostępu (`grants` albo `acls`), dopisz też dostęp Twoich urządzeń do `tag:usluga` na porcie 443.
2. Klucz: [https://login.tailscale.com/admin/settings/keys](https://login.tailscale.com/admin/settings/keys) → **Generate auth key** → **Reusable** włączone, **Tags** → `tag:usluga`, ważność 1 dzień.
3. W CT 101 (`pct enter 101` na `pve`):

   ```bash
   cd /opt/tailnet && touch .env && chmod 600 .env && grep -q '^TS_AUTHKEY=' .env || echo 'TS_AUTHKEY=' >> .env
   ```

   ```bash
   cd /opt/tailnet && read -rs -p "Klucz Tailscale: " k && sed -i "s|^TS_AUTHKEY=.*|TS_AUTHKEY=$k|" .env && unset k && echo
   ```

   Agent uruchamia potem węzły (`ssh pve-op app-deploy tailnet`). Ręcznie, z wynikiem od razu:

   ```bash
   cd /opt/tailnet && docker compose up -d && sleep 20 && for n in zdjecia ha pliki status kontenery; do docker compose exec $n tailscale status --self --peers=false; done
   ```

4. Home Assistant (od HA 2026.11 sekcja `http:` w `configuration.yaml` jest pomijana, ustawienie jest tylko w interfejsie): Ustawienia → System → Sieć → Serwer HTTP → **Odwrotne proxy**. Włącz **X-Forwarded-For** i dodaj zaufane proxy `192.168.51.12` (obok `192.168.51.24` z [lab](../../../../.ai/infra/compute/lab/kod/README.md), jeśli już jest), zapisz i uruchom HA ponownie, jeśli interfejs o to poprosi.

   Bez tego `https://ha.tail5ef6d5.ts.net` odpowiada błędem 400; `http://ha.home` działa w obu przypadkach.

## Aplikacje mobilne

- **Immich:** Ustawienia → Sieć → **Automatyczna zmiana adresu URL**: sieć domowa `http://192.168.51.12:2283`, adres zewnętrzny `https://immich.tail5ef6d5.ts.net`.
- **Home Assistant (Companion):** Ustawienia → Aplikacja towarzysząca → serwer → **Zewnętrzny URL** `https://ha.tail5ef6d5.ts.net`, **Wewnętrzny URL** `http://ha.home` dla domowej sieci Wi-Fi.

iPhone z Tailscale On Demand ma Tailscale wyłączony w domowym Wi-Fi, więc w domu otwiera adresy LAN; adresy `*.ts.net` działają w domu dopiero po ręcznym włączeniu Tailscale ([Adresy usług](../../../infra/nodes/network/kod/README.md#usługi-tylko-w-tailnecie)).

## Sprawdzenie

```bash
cd /opt/tailnet && for n in zdjecia ha pliki status kontenery; do echo "== $n"; docker compose exec $n tailscale serve status; done
```

Każdy węzeł pokazuje `https://<nazwa>.tail5ef6d5.ts.net (tailnet only)` i `proxy http://192.168.51.x:port`.
