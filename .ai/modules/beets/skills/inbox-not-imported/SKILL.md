---
name: inbox-not-imported
description: Finds out why uploaded music stays in muzyka-do-importu or does not appear tagged in the library - quiet hours, upload still changing, broken archive, non-audio leftovers, unmatched tracks; run when the owner says an upload did not show up or tags are missing.
---

# Procedure: upload not imported

Unit of work: the loop `.ai/modules/beets/kod/inbox-loop.sh` and the inbox `/mnt/crucial/media/muzyka-do-importu`. Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker).

## When
- Files are still in the inbox after more than an hour, an album is missing, or tracks arrived without tags.

## Steps
1. Look first: `ssh pve-op diag 101 docker` (both containers run), then `ssh docker 'docker logs --tail 50 beets'` (CT 103). [`.ai/modules/beets/kod/README.md` „Polecenia”]
2. Expected waits: quiet hours 01:30–05:00; the loop sleeps an hour between passes; it does not start while any inbox file changed in the last 2 minutes. [`inbox-loop.sh`]
3. Archives: `ERR archiwum uszkodzone` means the file went to `odlozone/archiwa-uszkodzone/` and nothing from it was imported (typical: one part of a multi-part RAR). The owner uploads a complete one. [`inbox-loop.sh`; README „Jak dodać nową muzykę”]
4. Non-music files (pictures, `.url`) stay in the inbox by design. Only mp3, flac, m4a, ogg, wma and opus count as audio. [`inbox-loop.sh` `AUDIO`; README]
5. Ringtones (singles under 45 s) are in `dzwonki/`, worse copies in `odlozone/`, extra Spotify recordings in `odlozone/duplikaty-nagran/`. [`enrich.py`; `recordings.py`]
6. Tracks without a match keep their cleaned tags: `docker exec beets beet ls -f '$artist - $title' 'mb_trackid::^$'`; tracks without artist: `docker exec beets beet identify --report` (proposals and reasons). [README „Polecenia”]
7. A change of code or config is a repo change and a deploy ([DEPLOY.md](@/deploy/DEPLOY.md)); never edit files in `/opt/beets` in place, the running shell reads the loop script as it goes. [README „Wdrożenie (CT 101)”]

## Check
- The next pass logs `gotowe` and the files are gone from `albumy/` and `single/`. [`inbox-loop.sh`]
