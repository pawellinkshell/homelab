---
name: lastfm-key
description: Sets or replaces the Last.fm API key and shared secret of Navidrome in /opt/navidrome/.env; run when Navidrome says the Last.fm API key is not configured, scrobbling cannot be enabled, artist biographies are missing, or the key must be rotated.
---

# Procedure: Last.fm key

Unit of work: `ND_LASTFM_APIKEY` and `ND_LASTFM_SECRET` in `/opt/navidrome/.env`. Module card: [card.md](@/card.md); secrets: [standard](okf:platform/standards/secrets).

## When
- „Klucz-API Last.fm jest nieskonfigurowany”, or a new key (vault entry `Token Last.fm — Navidrome`). [`.ai/modules/navidrome/kod/README.md`; `.ai/platform/services/vaultwarden/kod/README.md`]

## Steps
1. Owner steps (an account and secrets): park them as a „Dla właściciela” ask. API account: https://www.last.fm/api/account/create. [README „Last.fm (HOM-119)”]
2. Owner, on `pve` as root: `pct enter 101`, then
   `cd /opt/navidrome && read -rs -p "API key: " K && echo && read -rs -p "Shared secret: " S && echo && [ -n "$K" ] && [ -n "$S" ] && { flock 9 && { [ ! -e .env ] || { awk '/^([ \t\v\f\r]|\302[\205\240]|\341\232\200|\342\200[\200-\212\250\251\257]|\342\201\237|\343\200\200)*#/{next} {n = $0; sub(/[=:].*/, "", n); bad = n ~ /(^|[^A-Za-z0-9_])ND_LASTFM_(APIKEY|SECRET)([^A-Za-z0-9_]|$)/ && !/^ND_LASTFM_(APIKEY|SECRET)=/; v = $0; sub(/^[^=:]*(=|:)([ \t\v\f\r]|\302[\205\240])*/, "", v); q = substr(v, 1, 1); s = substr(v, 2); if (q == "\"" || q == "\047") gsub(/\\./, "", s); else q = ""; if (bad || q != "" && !index(s, q)) {print ".env, wiersz " NR ": nie przepiszę go bezpiecznie, nic nie zmieniono (HOM-1060)" > "/dev/stderr"; exit 1}}' .env && b=$(mktemp .env.bak.XXXXXX) && chmod 600 "$b" && cp .env "$b"; }; } && t=$(mktemp .env.XXXXXX) && { chmod 600 "$t" && { [ ! -e .env ] || grep -v -e '^ND_LASTFM_APIKEY=' -e '^ND_LASTFM_SECRET=' .env || [ $? -eq 1 ]; } > "$t" && printf 'ND_LASTFM_APIKEY=%s\nND_LASTFM_SECRET=%s\n' "$K" "$S" >> "$t" && mv "$t" .env || { rm -f "$t"; false; }; } && chown claude:claude .env && docker compose up -d navidrome; } 9< .; unset K S
   Only the two Last.fm lines are replaced, also when `.env` lacks a final newline; `TS_AUTHKEY` stays (HOM-1050); the temp file from `mktemp` and the backup get `chmod 600`, so `.env` stays 0600 under any umask; a read or write error leaves `.env` unchanged; other `ND_LASTFM_*` keys stay; the previous `.env` is first copied to a new `.env.bak.XXXXXX` (0600, earlier copies are kept), and without that copy nothing is written (HOM-1060); all `.env` writers share a lock on `/opt/navidrome` (HOM-1052). Compose runs only after the swap and `chown` succeeded. Before that, the line refuses (prints the line number, changes nothing) when a non-comment line (comment: `#` after any Unicode blanks, not after a letter) mentions `ND_LASTFM_APIKEY`/`ND_LASTFM_SECRET` other than as exact `KEY=…` at line start, or its value (after the blanks compose-go `isSpace` skips: space, tab, `\v`, `\f`, `\r`, NEL, NBSP; U+2003 or a letter such as `Ó` in `X=Ó'Brien` starts an unquoted value; [parser](https://github.com/compose-spec/compose-go/blob/20aa12e89d69b699be14488eba53e2f192d0bfdd/dotenv/parser.go)) opens with a quote or apostrophe that does not close on the same line (a backslash escapes the next character, so a quote after `\` does not close it but one after `\\` does; multiline value; quotes later in the value or in an inline comment do not block the write); the owner fixes that line by hand (HOM-1060). [README; `.ai/modules/navidrome/kod/.env.example`]
3. Owner: in Navidrome user menu → Personalizacja → „Scrobbluj do Last.fm”, then „Yes, allow access” on Last.fm. [README]

## Check
- The Last.fm switch in Navidrome can be enabled; `python3 .ai/platform/services/smoke/kod/smoke.py navidrome`.
