# Deploy of module `ha-asus-ladowanie`

Deploy knowledge for the ASUS charging package. Code stays in `deploy/ha-asus-ladowanie/` until T8 (HOM-867, D1); this file only routes. Card: [ha-asus-ladowanie](@/card.md); target if ever revived: [Home Assistant VM 100](okf:infra/compute/homeassistant).

- Not deployed and not to be deployed: archived proposal (HOM-20, HOM-421). [`docs/asus-ladowanie-gniazdko.md:3`]
- No pipeline: the folder holds only `asus_ladowanie.yaml`, no `manifest.json`, so there is no pve-op target, no smoke and no rollback, and `generated.md` has no Runtime section. [`deploy/ha-asus-ladowanie/`]
- How the file was meant to be installed: by hand as the HA package `/config/packages/asus_ladowanie.yaml`, with `homeassistant: { packages: !include_dir_named packages }` in `configuration.yaml`, only after a new owner decision, and with the placeholder entities replaced. Not into `automations.yaml`. [`asus_ladowanie.yaml:1-7`]
- Reviving it needs a new owner decision first, plus a plug that feeds only the ASUS charger. [doc header and „Warunek sprzętowy”]
- The doc's test plan runs outside 01:15–05:00 and only after the owner approves. [doc „Plan testów”]
- A change under `deploy/ha-asus-ladowanie/` goes to the owner for merge: it is in neither `stosy` nor `komponenty`, so the `/deploy/` rule applies. [`scripts/agent/klasy.json`]
- Check after a change: `python3 scripts/checks/check_syntax.py --all` with PyYAML. [doc, HOM-402 note]
