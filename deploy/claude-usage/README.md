# claude-usage

Podsumowanie zużycia Claude dla kafelka **AI → Claude: limity** na Homepage ([HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)). Działa w CT 103.

| Pozycja na kafelku | Skąd |
|---|---|
| Limit 5 h, limit tygodniowy (procent, odnowienie) | To samo źródło co `/usage` w Claude Code, z tokenem logowania konta `claude` |
| Dodatkowe kredyty (wykorzystane / limit miesięczny) | jak wyżej (`extra_usage`) |
| Tokeny CT 103 (dziś, 7 dni) | Transkrypcje sesji `~/.claude/projects/**/*.jsonl` |
| Cezar CT 104 (tokeny i koszt, dziś, 7 dni) | `cezar-api GET /runs` (`tokensUsed`, `costUsd`) |

Tokeny CT 103 to wejście + zapis do cache + wyjście. Odczyty z cache są pominięte: to ten sam kontekst czytany przy każdej odpowiedzi i zawyżałby liczby kilkadziesiąt razy. Pozycja Cezara to `tokensUsed` z jego przebiegów.

## Jak działa

- `claude-usage.timer` co 5 min uruchamia `claude-usage.service` (oneshot, użytkownik `claude`). Skrypt zapisuje `/var/lib/claude-usage/usage.json`: same napisy, bez tokenów i bez treści rozmów.
- `claude-usage-http.service` wystawia tylko katalog `/var/lib/claude-usage` na [http://192.168.51.15:8770/usage.json](http://192.168.51.15:8770/usage.json) (LAN, użytkownik dynamiczny bez uprawnień).
- Homepage czyta plik widgetem `customapi` co minutę.

## Token logowania

- Skrypt czyta token z `~/.claude/.credentials.json` i wysyła go tylko do `api.anthropic.com`. Nie wypisuje go, nie loguje i nie zapisuje.
- Skrypt nigdy nie odświeża tokenu (to zmieniłoby go pod działającym Claude Code). Gdy token wygaśnie, kafelek pokazuje „brak danych”, aż Claude Code sam go odnowi.
- Źródło limitów nie jest oficjalnie opisanym API. Gdy się zmieni, limity i kredyty pokażą „brak danych”, a tokeny dalej będą liczone.

## Wdrożenie (CT 103, root)

Konto `claude` w CT 103 nie ma `sudo`. Pierwsza instalacja: właściciel albo agent z przełącznikiem `claude-gate` na `pve` (`pct push` + `pct exec 103`):

```bash
install -m 0755 claude-usage /usr/local/bin/claude-usage
install -m 0644 claude-usage.service claude-usage.timer claude-usage-http.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now claude-usage.timer claude-usage-http.service
systemctl start claude-usage.service
curl -s http://192.168.51.15:8770/usage.json
```

Kolejne wersje: `ssh pve-op deploy claude-usage` (komponent w `deploy/pve-op/policy.toml`, `manifest.json` obok).

## Kopia i aktualizacje

- Kopia: brak danych do kopiowania; plik powstaje co 5 min od nowa. Skrypt i unity są w repo, CT 103 jest w nocnym `vzdump`.
- Aktualizacje: Python i system przez `unattended-upgrades` w CT 103; skrypt z repo przez `pve-op deploy claude-usage`. Brak obrazów Docker i pakietów spoza apt.

## Testy

```bash
python3 deploy/claude-usage/test_claude_usage.py
```
