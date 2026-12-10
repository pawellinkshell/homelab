---
name: pdf-password
description: Adds or removes a password tried by the Paperless workflow „PDF: zdejmij hasło” for encrypted PDFs, through the owner's panel or the pdf-haslo script that reads the password with read -rs; run when a PDF was imported without text and the log says could not unlock document.
---

# Procedure: PDF passwords

Unit of work: `.ai/modules/paperless/kod/pdf-haslo` (in CT 101 as `/opt/paperless/pdf-haslo`, outside the manifest: a deploy never installs or runs it). Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker).

## When
- A password-protected PDF arrived without text and `docker compose logs webserver` shows `could not unlock document`. [`.ai/modules/paperless/kod/README.md` „PDF-y z hasłem”]
- The owner wants a password added to or removed from the list.

## Steps
1. The agent never asks for, prints or stores a password. Count only: `/opt/paperless/pdf-haslo --ile` (creates the workflow if missing, prints the number of passwords). [`pdf-haslo` header]
2. Owner step (park it as a „Dla właściciela” ask in Linear): either Homepage tile „Hasła do PDF-ów” → **PDF: zdejmij hasło** → **Akcje** → field **Hasła**, one per line (works from the iPhone), or in CT 101 `/opt/paperless/pdf-haslo` (add) / `--usun` (remove); the script reads the password with `read -rs` and passes it on stdin, never in argv. [README; `pdf-haslo`]
3. A document imported before the password was added: the owner opens it → **Akcje → Usuń hasło**. The workflow runs only when a document is added. [README]

## Check
- `pdf-haslo --ile` shows the expected count; a new protected PDF gets a second version with text (log `Unlocked document … using workflow action`).
- Passwords sit in plain text in the Paperless DB and the nightly export (`eksport/manifest.json`); never copy either into the repo, Linear or a PR. [README]
