# Triage criteria for team HOM

Read the section for the candidate kind you are judging.

**Too thin to tell**: the description is empty and the title does not say what is broken or
wanted (for example only „Pomysł” or „Test”). Then propose no value at all, neither a priority
(4 Low is not a safe default) nor a label, and say that the text is too thin to tell.

## Priority (Linear 1 Urgent, 2 High, 3 Medium, 4 Low)

- **1 Urgent**: a service or host is down now, data is at risk (backup broken, disk failing),
  or a security exposure is open. Rare: if you hesitate, it is 2.
- **2 High**: something live is broken or degraded but has a workaround (a deploy failed and
  the old version runs, a nightly job failed once), or the issue blocks other open work
  (an epic stage others wait on).
- **3 Medium**: planned improvement or feature with a clear outcome; agent-factory work
  (Orca, review, models) that nothing waits on.
- **4 Low**: measurement, research, cleanup, „Pomysł”, doc polish.
- An issue with the owner label `czeka-na-właściciela` keeps the priority of its content; the
  label is not a reason for a higher one.

## Type label (exactly one)

- `Bug`: something that worked or should work does not (failed deploy, wrong value, crash).
- `Feature`: a new capability or a migration stage.
- `Improvement`: a better version of what already works (speed, cost, clarity, a cleanup).
- `Pomysł`: a loose idea without a decided outcome or acceptance criteria.
- `Do sprawdzenia`: a documented fact not yet verified on the host.

## Area labels (zero or more, only from the task's `Obszary:`)

Match the service, host or subsystem the issue changes, not the tool that reported it:
`lenovo-pve` (main Proxmox host, CTs, VM 100), `asus-pbs` (backup server), `backup` (vzdump,
PBS jobs, the nightly copy), `sieć` (router, DNS, Tailscale, bonds, addresses), `pve-op`
(operator lane and its ops), `bezpieczeństwo` (tokens, keys, gates, exposure),
`smart-home`/`glos` (Home Assistant, Aqara, voice), `immich`, `paperless`, `firefly`
(finances), `poczta` (mail filtering), `dokumentacja` (docs and OKF cards only). Agent-factory
work (Orca, review, workflows) has no area label yet: leave the area empty and say so
instead of forcing one.

## Duplicates

Same outcome = duplicate (two issues both asking to deploy Immich v3.4.2). Same symptom,
different target = related, not duplicate (deploy of `glos` failed vs deploy of `smoke` failed).
A newer issue that is a step of an older epic is a child, not a duplicate: propose setting the
parent.

## Układ raportu (on demand in chat; the Orca report is built by the script)

```
**Triaż Linear <data>** · <zakres>

### Do uzupełnienia (n)
- HOM-x „tytuł” — <propozycja> (priorytet Medium; etykiety Bug, backup). Powód: <dowód>.
### Możliwe duplikaty (n)
- HOM-a i HOM-b — <które zostaje, które zamknąć>. Powód: <dowód>.
### Etykieta „czeka-na-właściciela” na zamkniętym zadaniu (n)
### Zastój (n)
### Etykieta agent bez kryteriów akceptacji (n)

Bot niczego nie zmienił. Każdy wiersz to propozycja do Twojej decyzji.
```

Leave out empty sections. Write the rows in Polish, short, with the evidence in the reason.
