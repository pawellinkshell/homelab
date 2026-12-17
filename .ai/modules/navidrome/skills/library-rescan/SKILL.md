---
name: library-rescan
description: Runs a full Navidrome library scan and checks the tag settings (genres from STYLE, album grouping); run after a change of navidrome.toml or ND_PID_ALBUM, or when genres, moods or album grouping look wrong although the files are in the library.
---

# Procedure: full library rescan

Unit of work: `.ai/modules/navidrome/kod/navidrome.toml`, the `ND_PID_ALBUM` and scanner variables in `.ai/modules/navidrome/kod/docker-compose.yml`, and the database in `data`. Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker).

## When
- `navidrome.toml` changed, or genres from `STYLE` or albums look wrong. New files alone need nothing: the folder watch and the hourly scan pick them up. [`.ai/modules/navidrome/kod/README.md`]

## Steps
1. Look first: `ssh pve-op diag 101 docker` (the containers run).
2. Deploy the changed file per [DEPLOY.md](@/deploy/DEPLOY.md).
3. In CT 101: `cd /opt/navidrome && docker compose exec navidrome /app/navidrome scan --full`. This is a host command inside the container, not a pve-op operation: use the lanes of CLAUDE.md „Host access”. [README]
4. `Tags.Genre` aliases in `navidrome.toml` must keep the default list of Navidrome 0.64 besides `style`; re-check it on a version upgrade. [`navidrome.toml` comment]

## Check
- A track with a style shows both genres (for example „House” and „Electro House”). [README]
- `python3 .ai/platform/services/smoke/kod/smoke.py navidrome`.
