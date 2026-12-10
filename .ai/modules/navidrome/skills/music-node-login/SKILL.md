---
name: music-node-login
description: Logs the Tailscale sidecar `music` of Navidrome back into the tailnet with a one-time auth key the owner generates; run when https://music.tail5ef6d5.ts.net stops working while the LAN address answers, when the node shows as logged out or removed, or after ts-state was lost.
---

# Procedure: log in the node `music`

Unit of work: the sidecar `tailscale` of the stack (`ts-state`, `ts-config/serve.json`) and `TS_AUTHKEY` in `/opt/navidrome/.env`. Module card: [card.md](@/card.md); secrets: [standard](okf:platform/standards/secrets).

## When
- Off-home access fails while `http://192.168.51.12:4533` works (Navidrome has its own network, so the LAN does not depend on the node). [compose comment; `.ai/modules/navidrome/kod/README.md` „Tailscale”]

## Steps
1. These are owner steps (Tailscale admin and a secret): park them as a „Dla właściciela” ask. Logging in through the link in the container logs does not work (`tailscale up` waits 60 s, then the container restarts with a new link). [README „Tailscale”]
2. Owner: Settings → Keys → Generate auth key, not „Reusable”, valid 1 day; in Machines remove a stale node `music`, otherwise the new one is named `music-1`. [README „Logowanie węzła”]
3. Owner, in CT 101 (`pct enter 101` on `pve`):
   `cd /opt/navidrome && read -rs -p "Klucz Tailscale: " k && echo && [ -n "$k" ] && { flock 9 && { [ ! -e .env ] || { awk '/^([ \t\v\f\r]|\302[\205\240]|\341\232\200|\342\200[\200-\212\250\251\257]|\342\201\237|\343\200\200)*#/{next} {n = $0; sub(/[=:].*/, "", n); bad = n ~ /(^|[^A-Za-z0-9_])TS_AUTHKEY([^A-Za-z0-9_]|$)/ && !/^TS_AUTHKEY=/; v = $0; sub(/^[^=:]*(=|:)([ \t\v\f\r]|\302[\205\240])*/, "", v); q = substr(v, 1, 1); s = substr(v, 2); if (q == "\"" || q == "\047") gsub(/\\./, "", s); else q = ""; if (bad || q != "" && !index(s, q)) {print ".env, wiersz " NR ": nie przepiszę go bezpiecznie, nic nie zmieniono (HOM-1060)" > "/dev/stderr"; exit 1}}' .env && b=$(mktemp .env.bak.XXXXXX) && chmod 600 "$b" && cp .env "$b"; }; } && t=$(mktemp .env.XXXXXX) && { chmod 600 "$t" && { [ ! -e .env ] || grep -v '^TS_AUTHKEY=' .env || [ $? -eq 1 ]; } > "$t" && printf 'TS_AUTHKEY=%s\n' "$k" >> "$t" && mv "$t" .env || { rm -f "$t"; false; }; } && chown claude:claude .env && docker compose up -d; } 9< .; unset k`
   `.env` also holds the Last.fm keys: the command replaces only the `TS_AUTHKEY` line; an empty key or a read or write error leaves the file unchanged; all `.env` writers share a lock on `/opt/navidrome` (HOM-1052); the previous `.env` is first copied to a new `.env.bak.XXXXXX` (0600, earlier copies are kept), and without that copy nothing is written (HOM-1060). Before that, the line refuses (prints the line number, changes nothing) when a non-comment line (comment: `#` after any Unicode blanks, not after a letter) mentions `TS_AUTHKEY` other than as exact `KEY=…` at line start, or its value (after the blanks compose-go `isSpace` skips: space, tab, `\v`, `\f`, `\r`, NEL, NBSP; U+2003 or a letter such as `Ó` in `X=Ó'Brien` starts an unquoted value; [parser](https://github.com/compose-spec/compose-go/blob/20aa12e89d69b699be14488eba53e2f192d0bfdd/dotenv/parser.go)) opens with a quote or apostrophe that does not close on the same line (a backslash escapes the next character, so a quote after `\` does not close it but one after `\\` does; multiline value; quotes later in the value or in an inline comment do not block the write); the owner fixes that line by hand (HOM-1060). [`.ai/modules/navidrome/kod/.env.example`; README]
4. Owner: in Machines on `music` choose „Disable key expiry”. `TS_AUTH_ONCE=true`: the key is used only while the node is logged out, afterwards `ts-state` keeps the login. [README; compose]

## Check
- `https://music.tail5ef6d5.ts.net` opens from a tailnet device; `ssh pve-op diag 101 docker` shows the sidecar running.
