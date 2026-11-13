# smoke

Testy działania wszystkich stosów co 30 min dla kafelka **Aktualizacje → Testy działania** na Homepage ([HOM-174](https://linear.app/pawel-linkshell-homelab/issue/HOM-174)). Działa w CT 103.

## Jak działa

- `homelab-smoke.timer` (co 30 min, o :07 i :37) uruchamia `homelab-smoke.service` (oneshot, użytkownik `claude`).
- Usługa wywołuje `/usr/local/lib/homelab-smoke/smoke.py --zapisz /var/lib/claude-usage/smoke.json`. Plik zawiera stan, liczby ✅ ❌ ⏭️, nieudane testy, pominięte stosy, godzinę i pełną listę wyników. Nie zawiera tokenów.
- `claude-usage-http.service` (komponent [`claude-usage`](../claude-usage)) wystawia plik na [http://192.168.51.15:8770/smoke.json](http://192.168.51.15:8770/smoke.json). Homepage czyta go co 5 min.
- ❌ w testach to wynik dla kafelka, nie awaria usługi systemd (`SuccessExitStatus=1`).
- Aplikacje skrypt sprawdza przez bramkę podglądu (HOM-247): zdrowie przez `:8200/zdrowie/<usługa>`, dane Immicha i Paperlessa przez `:8201`/`:8202` z tokenem agenta `~/.config/homelab/bramka-token` konta `claude`. Bezpośrednio tylko DNS i Paperless MCP `:8130`. Opis: [docs/aktualizacje.md](../../docs/aktualizacje.md#testy-dzia%C5%82ania-us%C5%82ug-hom-174-hom-194).

`smoke.py` i `smoke.json` to kopie plików z [`scripts/smoke`](../../scripts/smoke). Test `test_smoke_copy.py` pilnuje, żeby były identyczne: po zmianie w `scripts/smoke` skopiuj oba pliki tutaj.

## Wdrożenie

```bash
ssh pve-op deploy-diff smoke
ssh pve-op deploy smoke
```

Komponent jest na liście `[deploy]` w `deploy/pve-op/policy.toml`. Kolejne wersje: ta sama komenda po merge'u.

## Kopia i aktualizacje

- Kopia: CT 103 jest w nocnym `vzdump` (`all=1`). Plik wyniku odtwarza się sam przy następnym uruchomieniu.
- Aktualizacje: system CT 103 przez `unattended-upgrades`; skrypt używa tylko biblioteki standardowej Pythona, nowe wersje wchodzą przez `ssh pve-op deploy smoke`.
