---
type: Module
description: Engine part linear - everything about our work tracker Linear (team HOM), the client, the plan limit, the automatic archiving and its rules, issues Linear refused, skills for archiving and triage.
domain: agent-factory
code_refs: [.ai/platform/engine/linear/kod/**, .ai/platform/engine/linear/skills/**]
docs: [.ai/platform/engine/linear/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:28:51Z}
stale_after: "2027-03-31"
---
# Engine part: linear (the work tracker)

Part of [engine](../card.md). The one place for Linear knowledge (HOM-2192); other cards point here. The rule that work is tracked: policy [linear-tracking](../../policies/linear-tracking.md). Sources in brackets.

## Facts
- The agent also has write scope for the `kod/` of the `triage`, `triaz`, `raport`, `okf` engine parts, which have no agent of their own (owner consent 2027-01-01, HOM-2202). [HOM-2235]
- Parts: archive rules and the tidy-up job in `kod/`; the client `.ai/platform/engine/pr-flow/kod/linear` (its gate rules name that path); triage code in [triaz](../triaz/card.md); skills `linear-archiwizacja` and `linear-triaz` in `skills/`, found through the stubs in `.claude/skills/` and in the bot folder `.ai/orca/boty/homelab/skills/`.
- Client: `get`, `list`, `comments`, `comment -f [--key K] [--raport]`, `create [--key K]`, `update`, `label-create`, `gql`, `przywroc`, `archiwizuj-zakonczone`; `--help` has the options. One comment or issue per key (marker `agent-key: K`): after a timeout run it again with the same key. [pr-flow/kod/linear]
- Exit codes: 2 usage or unknown name, 3 API, 4 no key on this host, 5 could not read what exists and wrote nothing, 6 the report check failed, 7 refused for the plan limit and the content is kept.
- Keys: `claude-ct103` and `claude-ct104`, both in `~/.config/homelab/linear-token`, personal keys of the owner, so writes show the owner as author (HOM-589); with a token of the Linear app the client signs with `LINEAR_ROLA` (HOM-623). The laptop has none: `ssh ct103-orca`. [card [secrets](../../../okf/secrets.md)]
- Free plan: nominally 250 active issues, open and closed alike; Linear refused new ones at about 275 (December 2026). Archived issues do not count.
- Job `ct103-zadanie linear` (timer `ct103-linear`, every 6 h, CT 103) runs `kod/porzadek`: archive, then create the parked issues. At most 150 issues per run; when 235 or more active ones remain, a second pass with a grace of 12 h. No pve-op, so the backup window does not stop it. [kod/porzadek]
- Each run writes one ledger event `planning.tracker.tidied`: archived, kept by reason, created, errors. Alarm on the iPhone (exit 1 of the job): any error, or 255 active at the end (once a day). `ct103-zadanie higiena` runs `porzadek swiezosc`, which alarms when the last run is older than 13 h. When the owner's daily digest goes out, it ends with the line of `porzadek stan`.
- A `create` refused for the limit keeps all its arguments in a comment of HOM-2195 and exits 7; the job creates the issue after it made room. `comment` on an archived issue restores that one issue first and says so on stderr. [pr-flow/kod/linear]

Archived: state Done, Canceled or Duplicate, and no reason below. Sub-issues go before their parent, because Linear archives them with it. [kod/archiwum.py]

| Reason to keep | What ends it |
|---|---|
| `grace`: closed or last commented under 24 h ago | time |
| label `czeka-na-właściciela` | the owner or the session that finished the ask takes the label off; the digest lists issues kept over 7 days |
| `owner ask after the close`: a comment starting with „Dla właściciela” | taking the owner label off after that comment |
| `in work`: an open PR, or a remote branch `hom-NNNN` with a commit in the last 7 days | merge or close of the PR; 7 days without a commit |
| open or kept sub-issues, at any depth | closing them, or the end of their own reason |
| audit summary target (HOM-1461) | nothing, on purpose: the weekly audit comments there |
| changed after the read, labels not read to the end, refused by Linear | the next run reads again |

## Do
- Let the job archive; nobody asks the owner for it. For information run the dry run (skill `linear-archiwizacja`).
- After exit 7 leave the issue to the job.
- Undo: `linear przywroc HOM-x …` with the ids of the event, then reopen the issue or give it the owner label, else the next run archives it again.
- A wider archive rule (state, grace, a reason that ends sooner) goes through a PR the owner merges.

## Don't
- Never delete issues, close one without proof, or archive an open one, also not through `gql`.
- Never bypass the client for a write: other writers do not restore an archived issue.

## Check
- `python3 .ai/platform/engine/linear/kod/test_archiwum.py` and `test_porzadek.py` (oracle `linear-unit-tests`); in CT 103 `kod/porzadek stan`.
