---
name: new-tile
description: Adds a tile, a tile group or a whole page to the start panel (config/services.yaml, settings.yaml, custom.css, custom.js); run for every new host, guest or app, or when a group moves to another page. Returns the changed config files with a green check_homepage.py.
---

# Procedure: new tile, group or page

Unit of work: `.ai/modules/homepage/kod/config/`. Module card: [card.md](@/card.md); pages, addresses and panel Dom: `.ai/okf/homepage-layout.md`.

## When
- A new host, guest or app, or a new group or page. A shortcut for the family goes to `kod/dom/`, not here (`.ai/modules/homepage/kod/README.md`, „Nowa aplikacja dla rodziny”).

## Steps
1. Tile: put it in an existing group of `config/services.yaml` with link, description, `proxmoxNode` and `proxmoxVMID`; an app tile also gets `lan` and `tailscale`. One full tile per host and app: updates and history are rows of the collective tiles. A CT also needs `LXC_TILES` in `kod/hoststats/hoststats.py`.
2. An app with its own login: end the description with `· login: <login>` and quote the whole value (a bare `: ` breaks YAML). Which login goes where: pocket-id kod/README.md, „Gdzie jaki login”. Never on panel Dom (HOM-407).
3. New group: a `tab` in `config/settings.yaml` → `layout`, or the group shows on every page.
4. New page, besides the `tab`: an icon in `config/custom.css` (`#<Name>-tab`), a short bar label when the name is long, and a place in the mobile bar or in `MORE` of `config/custom.js` plus the `li:has(...)` hide list in `config/custom.css`.
5. A tile with an address needs a Gatus probe in `kod/gatus/config.yaml`.

## Check
- `python3 .ai/platform/engine/checks/kod/check_homepage.py`; for a new group or page also the screenshots of [look-change](@/skills/look-change/SKILL.md).
