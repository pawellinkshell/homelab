---
name: converter-errors
description: Handles a file the konwerter container could not turn into a PDF (it sits in do-konwersji/_bledy with a .blad.txt reason), reads the reason and logs, and retries it once the cause is fixed; run when the owner says an uploaded ZIP, pptx, docx or Pages file never appeared in Paperless.
---

# Procedure: converter failures

Unit of work: `.ai/modules/paperless/kod/konwerter/konwerter.py` (container `konwerter`, watches `/mnt/crucial/dokumenty/do-konwersji`, converts through `gotenberg`, writes to `consume/`). Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- A file put into FileBrowser source `do-konwersji` did not show up in Paperless, or `do-konwersji/_bledy/` is not empty. [`.ai/modules/paperless/kod/README.md` „Konwerter”]

## Steps
1. A file is taken only after it has not changed for 60 s (passes every 20 s); wait two minutes after the upload before treating it as stuck. [`konwerter.py` `STABLE_SECONDS`, `POLL_SECONDS`]
2. Read the reason: `do-konwersji/_bledy/<name>.blad.txt`, and `docker compose logs konwerter` (lines `BŁĄD …`). [`konwerter.py:45-50,237-252`]
3. Gotenberg 5xx is retried twice; a file that keeps hitting a transient error (Gotenberg down) waits and goes to `_bledy` after 10 passes in a row. Check `docker compose ps gotenberg` and `docker compose logs gotenberg` first. [README; `KONWERTER_MAX_TRANSIENT`]
4. Formats LibreOffice cannot read (for example EPUB) stay in `_bledy`; tell the owner to export the file as PDF. [README „Test 2026-11-09”]
5. Retry after fixing the cause: move the file (not the `.blad.txt`) from `_bledy/` back into `do-konwersji/`, keeping its subfolder. The scan skips `_bledy`, so a file there is never retried by itself. [`konwerter.py:282-284`]
6. Never delete `consume/poczta`: `konwerter` keeps it even when empty (`KONWERTER_ZOSTAW`), because the mail import writes there (event `mail.attachment.saved`, [events.yaml](@/agent/events.yaml)).

## Check
- The PDF appears in Paperless with tags from the subfolders; the original sits in `oryginaly/`.
- `python3 .ai/modules/paperless/kod/konwerter/test_konwerter.py` after any change; deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (restarts `konwerter`).
