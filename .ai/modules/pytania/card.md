---
type: Module
description: Module pytania - stack in CT 101 that gives Home Assistant a Claude conversation agent (fake Ollama API, tool takeovers, daily limit, cost log) and Parakeet speech to text, context voice of home.
code_refs: [.ai/modules/pytania/kod/**]
docs: [.ai/modules/pytania/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T14:33:09Z}
stale_after: "2027-03-04"
---
# Module: pytania

Tier 2 module of domain [home](okf:domains/home) (context `voice`, „Asystent głosowy”): free questions and unknown commands from Home Assistant's Assist, answered by Claude on the owner's subscription, plus speech to text for any sentence. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)); HA itself is VM 100 ([compute](okf:infra/compute/homeassistant)). Computed facts: [generated.md](@/generated.md); agent: [AGENT.md](@/agent/AGENT.md); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `pytania` in `/opt/pytania`, LAN only: `claude` (container `pytania`, `serwer.py`, stdlib, `192.168.51.12:11434`) and `whisper` (`rhasspy/wyoming-whisper`, `--stt-library sherpa`, model Parakeet TDT 0.6B v3 int8, `pl`, 4 threads, Wyoming `192.168.51.12:10301`, 4 GB limit, started by `stt.py`). [`.ai/modules/pytania/kod/docker-compose.yml`]
- STT language (HOM-1962): Parakeet guesses the language and the image drops `--language` for it, so short commands sometimes came back in Cyrillic. `stt.py` subclasses the image's `SherpaTranscriber` and repeats a transcript with a non-Latin letter with Canary 1B v2 int8 (`pl` forced, about 1 s in total). Canary is not the main model: it writes „Tak.” for silence. Masking the tokens and Fluid Speech Pro were measured and rejected. An image bump that moves those classes stops the container (red smoke). [`stt.py`; README „Cyrylica zamiast polskiego”]
- STT choice (HOM-505/506): Parakeet needs about 0.5–0.8 s on this CPU against about 8 s for Whisper `medium-int8`; sherpa mode because `onnx-asr` in this image advertises only `ru` to HA. [compose comments]
- `claude` fakes Ollama with one model `claude:latest` (`GET /`, `/api/version`, `/api/tags`, `/api/ps`; `POST /api/show`, `/api/chat` as NDJSON or one object; an empty chat uses no quota). HA's Ollama integration is the conversation agent. [`serwer.py:527-640`]
- Each Claude call: `claude -p`, no tools, settings, MCP servers or saved session, model `PYTANIA_MODEL` (`haiku`), prompt on stdin, only the subscription token in the environment, 40 s timeout. Spoken answers: markdown stripped, at most 600 characters. [`serwer.py:39,48,145-186,213-224`]
- Plain question: own Polish system prompt, HA's prompt dropped, last question plus 6 earlier messages. [`serwer.py:55-59,196-210`]
- Commands with HA tools (HOM-376): Claude answers JSON, the reply carries `message.tool_calls`, HA runs them and returns role `tool`; Claude gets no HA token and unknown tools are dropped. HA's prompt goes along (≤ 12 000 characters); tool results go unwrapped, area aliases cut to the first name, ≤ 60 000 characters (HOM-500). Up to 4 tool rounds per command (HOM-501). [`serwer.py:43,49,91,253-362,472-524`]
- Light rules in the tool prompt (HOM-651/652): claim success only after a read confirms; colour 2000–6535 K from sensor „Barwa <pokój>”; a manual change turns „Światło adaptacyjne <pokój>” off. The sensor lags up to ~7 s (HOM-1262): a read batched after a colour change is dropped to the next round, and a read after a colour change is sent to HA only after 5 s (`ODSWIEZANIE`); an old value is read once more before reporting a failure. HOM-1464: after a colour change a `GetLiveContext` that does not name a „Barwa …” sensor keeps only its `area` (`odczyt_z_czujnikiem`), because a `domain: light` read never returns the colour. HOM-1589: the same split and delay apply after a `HassTurnOn` that lights a lamp (Hue lamps behind a relay join ~5–6 s later), for the first read only (`czeka_na_lampy`): domain `light` in the call, or a `light.` entity in HA's result, because Claude also turns on by name only; a read batched with a turn-on without a domain is dropped too. [`serwer.py` `bez_odczytu_po_zmianie`, `czeka_na_lampy`, `rozmowa_narzedzia`]
- Limit: `PYTANIA_LIMIT` (30) a day in `stan/licznik.json` (Europe/Warsaw day), one unit per question or command; follow-up rounds of a command are free only for tool calls this server issued within 300 s. Over the limit: a fixed answer, no Claude call. [`serwer.py:102-124,389-422,485-495`]
- Takeover log: a command that used tools and ended with an answer appends one line to `stan/przejecia.jsonl` (time, command text, tools with arguments, results cut to 300 characters); plain questions never. [`serwer.py:44,365-386,520-521`]
- Cost log: each successful call appends one line (time, service, model, tokens, raw tokens per model and kind, cost or `null` when unknown) to `stan/claude-koszty.jsonl`; `claude_koszty.py` is the source of two copies in other stacks. [`serwer.py:185`; `claude_koszty.py:1-13`]
- Published summary (HOM-1996): a thread of `claude` replaces `/opt/pub/pytania/summary.json` every 60 s (temp file and rename; its only mount under `/opt/pub`) with two rows: how and when the last Claude call ended (in memory, so „bez pytań od startu serwera” after a restart) and today's count against the limit. `generated_at` is the time of writing, because questions come irregularly; `error` only for a missing or empty token. No question, answer, command, tool name or CLI error text goes in. The tile „Stan modułów” draws it. [`serwer.py` `summary`, `publish`; `module.yaml` `publish`, `tile`]
- Events: emits `voice.takeover.recorded` and `voice.question.answered`; consumes `integration.pr.merged`. Carriers: [events.yaml](@/agent/events.yaml); other sides: the domain `wiring.yaml`.
- HA side (set up by hand): Wyoming integration on `:10301`, Ollama integration on `:11434` with „Kontroluj Home Assistant” = Assist, pipeline „Polski (Claude)” preferring local intents. [README „Ustawienia w Home Assistancie”]
- Secret: `sekrety/claude` (own `claude setup-token`, mode 600, uid 1000, vault item „Token Claude — pytania”, carried by CT 103 job `tokeny-claude`, HOM-1964). Standard: [secrets](okf:platform/standards/secrets). [README „Pliki w CT 101”]
- Hardening of `claude`: uid 1000, read-only root, `cap_drop: ALL`, `no-new-privileges`. No password on either port: anyone on the LAN can use up the daily limit. [compose; README „Bezpieczeństwo”]
- Backup: everything on the CT 101 disk (nightly vzdump `all=1`); model and counter rebuild. Standard: [backup](okf:platform/standards/backup). [README „Kopia i aktualizacje”]
- Monitoring: smoke `pytania` (model list through the gate route `/zdrowie/pytania`, Whisper `describe` on 10301; never `/api/chat`); Homepage tile with a site monitor (link only) and the module's rows on „Stan modułów”. Port 11434 stays closed to agents. [`.ai/platform/services/smoke/kod/moduly.json:430-443`; `.ai/platform/engine/bramka/kod/Caddyfile:138`; `.ai/platform/engine/zapora-agentow/kod/103.fw:24`; the start panel's services.yaml]

## Procedures
Loaded by path, one unit of work each (not Claude Code skills):
- `serwer.py` prompts and tool loop, `zestaw.py` + `zestaw.json`: [prompt-and-tool-loop](@/skills/prompt-and-tool-loop/SKILL.md).
- Counter, logs and token when answers fail: [answers-failing](@/skills/answers-failing/SKILL.md).
- `claude_koszty.py` and its copies: [cost-log](@/skills/cost-log/SKILL.md).
- No procedure, on purpose: `docker-compose.yml`, `Dockerfile`, `manifest.json` (changed only by a deploy or an image bump: [DEPLOY.md](@/deploy/DEPLOY.md)); `test_*.py` (checks, not work).

## Glossary
- przejęcie (takeover): a command Assist did not know that Claude executed through HA tools.
- limit: the daily count of questions and commands that may reach Claude.

## Do
- Change the stack in `.ai/modules/pytania/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never raise the daily limit without the owner; never print question or command texts into logs, Linear or a PR.
- Never give Claude a Home Assistant token; never call `/api/chat` in a check (it spends the quota).

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py pytania`; tests `.ai/modules/pytania/kod/test_*.py`.
