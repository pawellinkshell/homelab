# Forgejo czy GitHub dla domowej wiedzy

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-27](https://linear.app/pawel-linkshell-homelab/issue/HOM-27). To badanie i rekomendacja, nie wdrożenie. Opisy zewnętrznych narzędzi pochodzą z ich dokumentacji i wymagają potwierdzenia w próbie na własnych urządzeniach.

## Kontekst

Forgejo miał powstać w LXC na Proxmoxie głównie po to, żeby **synchronizować domowy vault Obsidiana „Dom”** między urządzeniami i mieć historię zmian. Od tego czasu dokumentacja labu trafiła do prywatnego repo na GitHubie (`pawellinkshell/homelab`), a PR-y, CI i przegląd agentów działają wokół GitHuba. Forgejo nie ma więc już roli dla dokumentacji labu. Pytanie dotyczy tylko vaulta.

## Porównanie

| Opcja | Utrzymanie | Prywatność | Telefon | Historia i kopia | Ocena |
|---|---|---|---|---|---|
| **Forgejo w LXC** | wysokie: nowy CT, baza, aktualizacje OS i obrazu, kafelek, backup, adres IP, dostęp spoza domu | pełna, dane u mnie | wtyczka Obsidian Git na iPhonie jest zawodna, a dostęp spoza domu wymaga Tailscale | pełna historia gita, backup przez `vzdump` | odpada: cały koszt „nowej usługi” dla jednego vaulta |
| **Obsidian Git → osobne prywatne repo na GitHubie** | zerowe po stronie labu | notatki leżą u zewnętrznego dostawcy (prywatne repo, bez szyfrowania po stronie klienta) | komputer: dobrze; iPhone: wtyczka działa słabo (ograniczenia iOS) | pełna historia, kopia „poza domem” za darmo | dobre, jeśli w vaultcie nie ma rzeczy wrażliwych |
| **Syncthing → CT 101** (nocny backup) | niskie: jeden kontener w CT 101, obraz pod Renovate i WUD, kafelek, dane w nocnym `vzdump` | pełna, nic nie opuszcza domu | brak oficjalnej aplikacji iOS (płatny, nieoficjalny klient); Android dobrze | tylko wersjonowanie Syncthing i kopie PBS | dobre dla komputerów i Androida, słabe dla iPhone’a |
| Obsidian Sync (usługa producenta) | zerowe | szyfrowanie end-to-end, ale płatne i u dostawcy | najlepsze (oficjalna aplikacja) | wersje plików zależnie od planu | rozważyć, jeśli iPhone jest głównym urządzeniem |
| iCloud Drive | zerowe | u Apple | dobre na iPhonie i Macu | bez gita | tylko przy ekosystemie Apple |

## Rekomendacja

**Nie budować Forgejo.** Jego jedyne uzasadnienie (vault) nie wymaga własnego serwera gita, a koszt z listy „nowa usługa” (kafelek, backup, trzy warstwy aktualizacji, adres IP, dostęp zdalny) byłby nieproporcjonalny. Dokumentacja labu zostaje na GitHubie.

Dla vaulta „Dom”:

1. **Domyślnie: osobne prywatne repo na GitHubie** (nie `homelab`, żeby notatki prywatne nie mieszały się z dokumentacją i dostępem agentów) z wtyczką Obsidian Git na komputerach. Zero utrzymania, historia, kopia poza domem.
2. **Jeśli w vaultcie są dane wrażliwe** (hasła, finanse, dokumenty tożsamości) albo ma zostać tylko w domu: **Syncthing do CT 101**, katalog w nocnym backupie. Wtedy powstaje zadanie wdrożeniowe według listy „nowa usługa”.
3. **Jeśli głównym urządzeniem jest iPhone**: żadna z samodzielnie hostowanych opcji nie działa dobrze, wtedy Obsidian Sync albo iCloud Drive.

Zadania wdrożeniowego w Backlogu nie zakładam przed decyzją: warianty 1 i 3 konfiguruje się na urządzeniach właściciela, bez zmian w labie. Po wyborze wariantu 2 powstanie zadanie na Syncthing.
