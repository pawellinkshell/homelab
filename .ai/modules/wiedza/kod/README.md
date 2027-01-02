# Wiedza agentów (HOM-453)

Strona z kartami wiedzy agentów (OKF, `.ai/okf/` i karty modułów i usług platformy, `.ai/modules/*/card.md` i `.ai/platform/services/*/agent/card.md`). Pokazuje graf połączeń między kartami, czytnik karty, filtry według domen i listę kart przeterminowanych.

| Gdzie | Adres |
|---|---|
| Dla ludzi | `https://lab.home:8175` (jedno logowanie Pocket ID, grupa `admin`) |
| Port w LAN (tylko Caddy w CT 107, bramka, Gatus; zapora CT 101) | `http://192.168.51.12:8175` |
| Stan budowania | `http://192.168.51.12:8175/zdrowie` → `ok <sha> <czas> karty=N` |
| Dla agentów (bramka) | `http://192.168.51.25:8200/zdrowie/wiedza`, cała strona: `/zdrowie/wiedza-strona` |

## Jak to działa

1. **Budowanie w CT 103:** zadanie `strona-okf` (oferta w [`module.yaml`](../module.yaml), timer o :07 i :37 z komponentu `claude`) działa z kopii repo na `origin/main`. Wypakowuje `.ai/` przez `git archive`, bez katalogu roboczego. Potem buduje stronę skryptem z powiązania `builder` (`zbuduj.py` części `okf`) i kopiuje `index.html` oraz `zdrowie` przez `ssh docker` do `/opt/wiedza/strona`. Działa tylko wtedy, gdy `main` się zmienił.
2. **Serwer w CT 101:** ten stos, czyli sam nginx bez roota i tylko do odczytu, z limitem 32 MB. Przyjmuje tylko GET i HEAD. Strona nie ładuje niczego z internetu: dane i skrypt są w `index.html`.

Repozytorium jest prywatne, więc stronę buduje CT 103, który ma już klon repo. CT 101 tylko ją serwuje.

## Pierwsza instalacja (agent, po scaleniu PR)

```bash
ssh pve-op self-update                 # polityka pve-op z nowym stosem „wiedza”
ssh pve-op deploy claude               # timer zadania strona-okf w CT 103
ssh pve-op mkdir-app 101 wiedza        # /opt/wiedza (właściciel claude)
(cd ~/homelab/.claude/worktrees/main-ro && .ai/modules/wiedza/kod/budowa/strona-okf --force)  # pierwsza strona; tworzy /opt/wiedza/strona
ssh pve-op deploy bramka               # /zdrowie/wiedza dla smoke i przeglądarki agentów
ssh pve-op deploy smoke
python3 .ai/platform/services/smoke/kod/wdroz.py wiedza  # wdrożenie stosu + smoke, przy błędzie wycofanie
ssh pve-op deploy lab                  # https://lab.home:8175
python3 .ai/platform/services/smoke/kod/wdroz.py homepage  # kafelek „Wiedza agentów” i wpis w Gatusie (CT 109)
```

Kolejność ma znaczenie:

- `strona/` musi powstać przed `app-deploy`. Inaczej Docker założy ją jako root i kopiowanie z CT 103 się nie uda.
- Bramka i smoke muszą być wdrożone przed `wdroz.py wiedza`. Smoke sprawdza stronę przez bramkę; bez trasy `/zdrowie/wiedza` dostaje 404 i wycofuje wdrożenie.

## Kopia zapasowa i aktualizacje

- Kopia: nie jest potrzebna. `strona/` odtwarza się przy następnym budowaniu (`strona-okf --force` z katalogu głównego kopii `main-ro`).
- Obraz nginx: Renovate łączy poprawki sam, a `homelab-renowacja` wdraża je i sprawdza smoke. WUD pokazuje nowe wersje.
- System CT 101 i CT 103: `unattended-upgrades`, jak wszędzie.

## Testy

```bash
python3 .ai/modules/wiedza/kod/budowa/test_strona_okf.py
```


## Forgejo czy GitHub dla domowej wiedzy

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-27](https://linear.app/pawel-linkshell-homelab/issue/HOM-27). To badanie i rekomendacja, nie wdrożenie. Opisy zewnętrznych narzędzi pochodzą z ich dokumentacji i wymagają potwierdzenia w próbie na własnych urządzeniach.

### Kontekst

Forgejo miał powstać w LXC na Proxmoxie głównie po to, żeby **synchronizować domowy vault Obsidiana „Dom”** między urządzeniami i mieć historię zmian. Od tego czasu dokumentacja labu trafiła do prywatnego repo na GitHubie (`pawellinkshell/homelab`), a PR-y, CI i przegląd agentów działają wokół GitHuba. Forgejo nie ma więc już roli dla dokumentacji labu. Pytanie dotyczy tylko vaulta.

### Porównanie

| Opcja | Utrzymanie | Prywatność | Telefon | Historia i kopia | Ocena |
|---|---|---|---|---|---|
| **Forgejo w LXC** | wysokie: nowy CT, baza, aktualizacje OS i obrazu, kafelek, backup, adres IP, dostęp spoza domu | pełna, dane u mnie | wtyczka Obsidian Git na iPhonie jest zawodna, a dostęp spoza domu wymaga Tailscale | pełna historia gita, backup przez `vzdump` | odpada: cały koszt „nowej usługi” dla jednego vaulta |
| **Obsidian Git → osobne prywatne repo na GitHubie** | zerowe po stronie labu | notatki leżą u zewnętrznego dostawcy (prywatne repo, bez szyfrowania po stronie klienta) | komputer: dobrze; iPhone: wtyczka działa słabo (ograniczenia iOS) | pełna historia, kopia „poza domem” za darmo | dobre, jeśli w vaultcie nie ma rzeczy wrażliwych |
| **Syncthing → CT 101** (nocny backup) | niskie: jeden kontener w CT 101, obraz pod Renovate i WUD, kafelek, dane w nocnym `vzdump` | pełna, nic nie opuszcza domu | brak oficjalnej aplikacji iOS (płatny, nieoficjalny klient); Android dobrze | tylko wersjonowanie Syncthing i kopie PBS | dobre dla komputerów i Androida, słabe dla iPhone’a |
| Obsidian Sync (usługa producenta) | zerowe | szyfrowanie end-to-end, ale płatne i u dostawcy | najlepsze (oficjalna aplikacja) | wersje plików zależnie od planu | rozważyć, jeśli iPhone jest głównym urządzeniem |
| iCloud Drive | zerowe | u Apple | dobre na iPhonie i Macu | bez gita | tylko przy ekosystemie Apple |

### Rekomendacja

**Nie budować Forgejo.** Jego jedyne uzasadnienie (vault) nie wymaga własnego serwera gita, a koszt z listy „nowa usługa” (kafelek, backup, trzy warstwy aktualizacji, adres IP, dostęp zdalny) byłby nieproporcjonalny. Dokumentacja labu zostaje na GitHubie.

Dla vaulta „Dom”:

1. **Domyślnie: osobne prywatne repo na GitHubie** (nie `homelab`, żeby notatki prywatne nie mieszały się z dokumentacją i dostępem agentów) z wtyczką Obsidian Git na komputerach. Zero utrzymania, historia, kopia poza domem.
2. **Jeśli w vaultcie są dane wrażliwe** (hasła, finanse, dokumenty tożsamości) albo ma zostać tylko w domu: **Syncthing do CT 101**, katalog w nocnym backupie. Wtedy powstaje zadanie wdrożeniowe według listy „nowa usługa”.
3. **Jeśli głównym urządzeniem jest iPhone**: żadna z samodzielnie hostowanych opcji nie działa dobrze, wtedy Obsidian Sync albo iCloud Drive.

Zadania wdrożeniowego w Backlogu nie zakładam przed decyzją: warianty 1 i 3 konfiguruje się na urządzeniach właściciela, bez zmian w labie. Po wyborze wariantu 2 powstanie zadanie na Syncthing.
