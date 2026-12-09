# Immich (CT 101, `/opt/immich`)

Biblioteka zdjęć. Opis biblioteki, kopii i dostępu agentów: karta OKF `immich` i [`docs/immich-duplikaty.md`](../../../../docs/immich-duplikaty.md).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/immich` |
| Adresy | `http://192.168.51.12:2283` (aplikacja na iPhonie, LAN i Tailscale); `https://lab.home:2283` (Caddy w CT 107, logowanie przez Pocket ID) |
| Wdrożenie | `ssh pve-op app-diff immich`, potem `python3 scripts/smoke/wdroz.py immich` (pliki z [`manifest.json`](manifest.json), od HOM-321) |
| Poza repo | `.env` (`DB_PASSWORD`, root `600`), `postgres/` (baza), `homelab-ca/homelab-ca.crt`, biblioteka `/mnt/crucial/immich` |

## Logowanie przez Pocket ID (HOM-321)

Pod adresem **`https://lab.home:2283`** strona logowania ma przycisk **„Zaloguj przez Pocket ID”** (passkey). Hasło działa dalej, pod oboma adresami. Aplikacja na iPhonie zostaje na `http://192.168.51.12:2283` i haśle; przełączenie jej na OIDC jest poza zakresem.

Jak Immich (v3.4.1, `server/src/services/auth.service.ts`) łączy konta: przy pierwszym logowaniu przez Pocket ID szuka konta po identyfikatorze OIDC (`sub`), a gdy go nie ma, po **adresie e-mail**, i zapisuje ten identyfikator w istniejącym koncie. Dlatego e-mail konta `pawel` w Pocket ID musi być **dokładnie taki sam** jak e-mail konta administratora Immicha. Inaczej Immich założy nowe, puste konto (gdy włączone jest „Auto register”). Logowanie hasłem (`passwordLogin`) jest niezależne od OAuth.

| Pole | Wartość |
|---|---|
| Klient w Pocket ID | nazwa `Immich`, *Callback URLs* `https://lab.home:2283/auth/login` i `https://lab.home:2283/user-settings`; PKCE może zostać włączone (Immich wysyła S256, gdy dostawca je obsługuje) |
| Ustawienia w Immichu | *Administration → Settings → Authentication Settings → OAuth*: włączone, *Issuer URL* `https://lab.home:1411`, Client ID, Client Secret, *Scope* `openid email profile`, *Signing algorithm* `RS256`, *Button text* `Zaloguj przez Pocket ID`, *Auto register* **wyłączone**, *Auto launch* wyłączone, *Mobile redirect URI override* wyłączone |
| Sekret | tylko w bazie Immicha (ustawienia systemu), wpisany w panelu administracji; nigdy w repo ani w `.env` |
| Certyfikat | `/opt/immich/homelab-ca/homelab-ca.crt` (z `http://lab.home/homelab-ca.crt`), w kontenerze `immich_server` przez `NODE_EXTRA_CA_CERTS`; bez niego Immich nie pobierze konfiguracji z `https://lab.home:1411` (`UNABLE_TO_GET_ISSUER_CERT_LOCALLY`) |

Test 16.11.2026 w CT 101 (kontener tymczasowy z obrazem `immich_server` v3.3.6, `openid-client` z obrazu): bez certyfikatu discovery Pocket ID kończy się `UNABLE_TO_GET_ISSUER_CERT_LOCALLY`, z `NODE_EXTRA_CA_CERTS` zwraca `issuer https://lab.home:1411`, PKCE `plain,S256`, podpis `RS256`.

Pod `http://192.168.51.12:2283` przycisk też się pokaże, ale logowanie nim się nie uda (ten adres powrotu nie jest zarejestrowany w Pocket ID). Tam loguj się hasłem.

Wyłączenie: w panelu Immicha wyłącz OAuth. Konto lokalne działa bez zmian.

## Wdrożenie przez pve-op (od HOM-321)

Jednorazowo właściciel oddaje katalog kontu aplikacji (uid 1000), jak przy innych stosach; `.env` i `postgres/` zostają bez zmian:

```bash
pct exec 101 -- chown 1000:1000 /opt/immich /opt/immich/docker-compose.yml /opt/immich/docker-compose.override.yml
```

Potem agent (`ssh docker`) kładzie certyfikat, a `pve-op` wgrywa pliki z `main` i robi `docker compose up -d`:

```bash
ssh docker 'mkdir -p /opt/immich/homelab-ca && curl -fsS http://lab.home/homelab-ca.crt > /opt/immich/homelab-ca/homelab-ca.crt'
ssh pve-op app-diff immich
python3 scripts/smoke/wdroz.py immich   # app-deploy + smoke, app-rollback przy ❌
```

Przed zmianą wersji Immicha najpierw zrzut bazy (`pg_dumpall` do `/opt/immich/pre-pr<N>.sql.gz`, [`docs/aktualizacje.md`](../../../../docs/aktualizacje.md)): `app-rollback` przywraca pliki, nie bazę po migracji.

Aktualizacje obrazów z Renovate nie wdrażają się same (Immich nie jest w `AUTO` w `scripts/smoke/renowacja.py`, powód w `RECZNE`, [HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)): Immich przy starcie migruje bazę Postgres, a `app-rollback` przywraca tylko pliki compose, więc automatyczne wycofanie uruchomiłoby stary obraz na nowej bazie. Po scaleniu PR Renovate agent czyta informacje o wydaniu, robi zrzut bazy (`docs/aktualizacje.md`, „Procedura wdrożenia (agent)”) i `python3 scripts/smoke/wdroz.py immich`. Do czasu wdrożenia stos jest na liście kafelka „Zgodność wdrożeń”.
