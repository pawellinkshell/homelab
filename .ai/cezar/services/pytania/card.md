---
type: Module
description: Voice questions stack in CT 101 (.ai/modules/pytania/kod): fake Ollama API for HA backed by Claude, Parakeet v3 STT (service `whisper`), daily limit.
service: pytania
domain: home
code_refs: [.ai/modules/pytania/kod/**, .ai/cezar/services/pytania/events.yaml, .ai/cezar/services/pytania/invariants.yaml, .ai/cezar/services/pytania/agent.yaml]
docs: [.ai/modules/pytania/kod/README.md, docs/asystent-glosowy.md]
generated: {by: claude-code/homelab, at: 2026-12-11T11:30:00Z}
stale_after: "2027-02-18"
---
# Pytania (service card)

Moved: module [pytania](okf:modules/pytania) (HOM-867 T6.8) now holds the contract, events, agent, deploy and procedures; this folder stays until T7.

Context „Asystent głosowy” (`voice`) of domain home (HOM-315). Smart-home facts (HA side, hubs, pipelines) stay in cards [smart-home](../../../okf/smart-home.md) and [smart-home-questions](../../../okf/smart-home-questions.md); this card does not copy them. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/pytania`; containers `claude` (`serwer.py`, fake Ollama API `192.168.51.12:11434`) and `whisper` (image `rhasspy/wyoming-whisper`, `--stt-library sherpa`, model Parakeet TDT 0.6B v3 int8, pl, Wyoming `:10301`; HOM-506: ~0.5 s vs ~8 s for Whisper medium; onnx-asr mode advertises only `ru` to HA, so not usable), LAN address only (invariant `lan-only-on-ct101`).
- Each question → `claude -p --tools "" --model haiku`; daily limit `PYTANIA_LIMIT` (30) in `stan/licznik.json`, one unit per question or command (follow-up rounds of a command are free only for tool calls this server issued within 300 s); over it a fixed answer.
- HOM-376: with HA tools Claude returns `tool_calls`, HA executes them; each takeover with tools is a line in `stan/przejecia.jsonl` (`voice.takeover.recorded`, read weekly by [glos](../glos/card.md)). Tool results reach Claude whole up to `MAKS_NARZEDZIE` 60,000 chars, unwrapped and with area aliases cut (HOM-500); never cap them with the 2,000-char user-text limit. HOM-501: up to `MAKS_RUNDY` 4 tool rounds per command (each round keyed via `wydaj`/`odbierz`, whole command counted once, one takeover line at the end; last round forces text); replay set `zestaw.json` + `zestaw.py` (simulated home, real local Claude, no HA, no counter): run it after any prompt or loop change.
- HOM-651/652 (`SYSTEM_NARZEDZIA`): after a light change read the state back (GetLiveContext; colour via sensor „Barwa <room>”, 2000–6535 K) and claim success only when the read confirms; „Światło adaptacyjne <room>” (also „światło naturalne”) is a switch, a manual colour/brightness change turns it off, say so. HOM-1262: the sensor lags up to ~7 s, so a read batched after a colour change moves to the next round and a read after a colour change goes to HA only after `ODSWIEZANIE` 5 s. HOM-1464: after a colour change a `GetLiveContext` that does not name a „Barwa …” sensor keeps only its `area` (`odczyt_z_czujnikiem`), because a `domain: light` read never returns the colour.
- Cost lines in `stan/claude-koszty.jsonl` (`voice.question.answered`, counts only).
- Token `sekrety/claude` (own `claude setup-token`); Claude never gets an HA token.
- Manifest + pve-op `[apps]`; image built locally by `app-deploy` when the Dockerfile changes (manifest `build`); after a Renovate bump the agent runs `app-deploy pytania`.

## Do
1. Change: run `.ai/modules/pytania/kod/test_serwer.py`, PR, `ssh pve-op app-deploy pytania`, then smoke.

## Don't
- Never raise the daily limit without the owner; never log question or command texts.
- Never call `/api/chat` in a check (it spends the quota).

## Check
- `python3 scripts/smoke/smoke.py pytania`; `ssh docker 'cat /opt/pytania/stan/licznik.json'`.

## Glossary
- **Takeover** („przejęcie”): a command Assist did not know that Claude executed through HA tools.
- **Limit**: daily count of Claude calls, Europe/Warsaw day.
