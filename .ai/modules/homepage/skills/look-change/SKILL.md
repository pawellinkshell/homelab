---
name: look-change
description: Changes the look of the start panel or panel Dom (custom.css, custom.js, layout) and checks it on screenshots at 1440 and 390 px; run for any visual change, a new page, or a report that the panel looks wrong on the iPhone. Returns the change with a Linear comment that holds the screenshots.
---

# Procedure: change of the panel's look

Unit of work: `custom.css`, `custom.js` and `settings.yaml` in `.ai/modules/homepage/kod/config/` and `.ai/modules/homepage/kod/dom/`. Module card: [card.md](@/card.md); mobile bar, colours, stale CSS on iOS: `.ai/okf/homepage-layout.md`.

## When
- A visual change is asked for, or a page or group was added ([new-tile](@/skills/new-tile/SKILL.md)).

## Steps
1. Load skill `frontend-design`. The panel is a daily tool used mostly on the iPhone: legibility, density and one consistent system win over novelty (HOM-238, HOM-239).
2. Only CSS and JS on top of Homepage, never a fork.
3. Screenshots from the branch: `python3 .ai/modules/homepage/kod/zrzuty/zrzuty.py --zrodlo galaz --linear HOM-xx` (all pages, 1440 and 390 px; `--panel dom` = the family panel). The preview runs in CT 109 on `192.168.51.26:39000+` in throwaway containers with `--memory`. The Claude toggles and menu badges fail there (CORS allows only `:3000`): expected.
4. Look at the screenshots yourself, never ask the owner for them. Link the Linear comment in the PR; never commit a screenshot.

## Check
- After the deploy ([DEPLOY.md](@/deploy/DEPLOY.md)): hard-refresh, then view the live panel at 1440 and 390 px through `http://192.168.51.25:8207/`.
