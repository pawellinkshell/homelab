---
name: answers-failing
description: Finds why the Claude voice assistant stops answering - reads the daily counter and the container log, tells apart limit, timeout, token and subscription errors, and replaces the Claude subscription token; run when Assist says „Nie mogę teraz odpowiedzieć”, „Dzienny limit pytań wyczerpany” or a timeout, or when the token must be renewed.
---

# Procedure: answers failing

Unit of work: `/opt/pytania/stan/licznik.json`, the log of container `pytania` and `/opt/pytania/sekrety/claude` in CT 101. Module card: [card.md](@/card.md).

## When
- The spoken answer is one of the three fixed texts (error, timeout, limit), or the smoke of `claude` fails.

## Steps
1. `python3 .ai/platform/services/smoke/kod/smoke.py pytania` (no quota used).
2. Count and log (numbers, lengths, tool names, errors; no question texts): `ssh docker 'cat /opt/pytania/stan/licznik.json; docker logs pytania 2>&1 | grep -E "pytanie|polecenie|potwierdzenie" | tail -20'`. [`serwer.py:94,219-231,476-507`]
3. Read the answer:
   - `limit wyczerpany`: the daily limit; it resets at midnight Europe/Warsaw. Raising `PYTANIA_LIMIT` needs the owner. [`serwer.py:50,100-122`]
   - `przekroczony czas 40 s`: Claude was slow; retry once, then check the subscription limits. [`serwer.py:38,224-227`]
   - `brak tokenu` / `pusty token`: the file `sekrety/claude` is missing or empty. [`serwer.py:131-140`]
   - `Claude Code: …`: the error text of the CLI (subscription limit, bad or expired token). [`serwer.py:163-168`]
4. New token: the owner runs `claude setup-token` and stores it in the vault item „Token Claude — pytania” (ask in the HOM-220 shape; the value never goes into chat). The agent then writes it with `.ai/platform/services/vaultwarden/kod/sekret pobierz "Token Claude — pytania" /opt/pytania/sekrety/claude --host docker --nadpisz` and checks mode 600 and uid 1000. The server reads the file on every call. [README „Pliki w CT 101”; `.ai/platform/services/vaultwarden/kod/sekret:1-24`; `serwer.py:150-155`]

## Check
- Smoke green; the next real question in the log ends with `odpowiedź … znaków` (the owner asks it, not the agent).
