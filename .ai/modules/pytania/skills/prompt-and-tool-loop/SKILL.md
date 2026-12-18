---
name: prompt-and-tool-loop
description: Changes how Claude answers in the voice assistant - the system prompts, the tool-call loop, round and length limits in serwer.py - and proves the change with the unit tests and the simulated-home replay set zestaw.py; run when a spoken command is carried out wrongly, an answer reads badly aloud, or a new complex command should work.
---

# Procedure: prompt and tool loop

Unit of work: `.ai/modules/pytania/kod/serwer.py` (prompts `SYSTEM`, `SYSTEM_NARZEDZIA`, the loop `rozmowa_narzedzia`) with `zestaw.py` and `zestaw.json`. Module card: [card.md](@/card.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md).

## When
- Claude picks a wrong tool, claims a success that did not happen, or answers too long or with markdown.
- A new kind of command (condition, several steps, follow-up question) should work.

## Steps
1. Reproduce as a case: add it to `przypadki` in `zestaw.json` (`pytanie`, optional `historia`, expected `stan`, `zawiera`, `nie_zawiera`); invented sentences only, never lines copied from the takeover log. [`zestaw.json` `_opis`]
2. Change `serwer.py`. Keep: unknown tools dropped, one counter unit per command, free follow-up only for calls the server issued, at most `MAKS_RUNDY` rounds with the last one forced to text, tool results never cut to the 2 000-character user-text limit (HOM-500). [`serwer.py:45,48,89,330-346,456-508`]
3. `python3 -m unittest .ai/modules/pytania/kod/test_serwer.py`.
4. Replay: `python3 .ai/modules/pytania/kod/zestaw.py` (`--tylko 5,6`, `--model`). It uses the local Claude login (e.g. in CT 103), a simulated home, no HA and no daily counter; each case costs 1–5 Claude calls on the subscription. [`zestaw.py:1-9`; README „Zestaw testowy złożonych pytań”]
5. PR `Closes HOM-n` (class B), merge, deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Check
- Replay result `Wynik: n/n`; `python3 .ai/platform/services/smoke/kod/smoke.py pytania` after the deploy; the voice test is the owner's.
