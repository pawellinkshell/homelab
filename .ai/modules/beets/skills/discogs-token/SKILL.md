---
name: discogs-token
description: Sets or rotates the Discogs user token of beets in /opt/beets/config/discogs.yaml; run when the log says "no Discogs token", the discogsfill step stops filling styles and labels, the token was revoked, or after rebuilding CT 101 without the config folder.
---

# Procedure: Discogs token

Unit of work: `/opt/beets/config/discogs.yaml` (`discogs: {user_token: ...}`), outside the repo and the manifest. Module card: [card.md](@/card.md); secrets: [standard](okf:platform/standards/secrets).

## When
- `no Discogs token: discogs.yaml next to the beets config` in the log, or a new token. [`.ai/modules/beets/kod/discogsfill.py`]

## Steps
1. Owner step (a secret): park it as a „Dla właściciela” ask; the token comes from the owner's Discogs account. [`.ai/modules/beets/kod/README.md`]
2. Owner, on `pve` as root: `pct enter 101`, then
   `cd /opt/beets/config && read -rs -p "Discogs token: " T && echo && (umask 077 && printf 'discogs: {user_token: %s}\n' "$T" > discogs.yaml) && unset T && chown 1000:1000 discogs.yaml && chmod 600 discogs.yaml`
   Owner `1000:1000` because the container runs as that user. [README; `.ai/modules/beets/kod/docker-compose.yml` `user`]
3. No restart: the plugin reads the file on each `beet discogsfill` run. [`.ai/modules/beets/kod/discogsfill.py`]

## Check
- `docker exec beets beet discogsfill 'artist:<name>'` prints a plan without the token error (tracks already checked are skipped); the file stays `600`.
- The file is in vzdump of CT 101 with `/opt/beets`. [README „Kopia i aktualizacje”]
