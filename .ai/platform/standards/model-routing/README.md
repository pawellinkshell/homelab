# Modele agentów i oszczędzanie tokenów

Cel: zużywać jak najmniej tokenów tam, gdzie wynik się nie pogorszy. Tam, gdzie oszczędność obniżyłaby jakość, nie oszczędzamy. Zadanie: [HOM-95](https://linear.app/pawel-linkshell-homelab/issue/HOM-95). Decyzja właściciela z 2026-11-08: tańsze modele wszędzie tam, gdzie się da.

Pełne tabele (kto, jakim modelem, gdzie to ustawić) są tylko w skillu [`.claude/skills/model-routing/SKILL.md`](../../../../.claude/skills/model-routing/SKILL.md), po angielsku. Ta strona je streszcza. Zmiana wiersza trafia tylko do skilla, żeby nie było dwóch rozjeżdżających się kopii ([HOM-742](https://linear.app/pawel-linkshell-homelab/issue/HOM-742)). Zasady dla agentów są w `CLAUDE.md`, sekcja „Token economy”.

## Skąd idą tokeny

Pomiar z 2026-11-06…08, CT 103 (wszystko na Opus): ponowne czytanie kontekstu ok. 61% kosztu, zapis do cache ok. 25%, odpowiedzi ok. 14%. Jedna długa sesja dała 42% całego czytania kontekstu. Przebiegi w CT 104: 44, $19.62, najwięcej `pr-review` ($7.79).

Dlatego najwięcej daje krótka sesja, a dopiero potem tańszy model.

## Kto co robi i jakim modelem (streszczenie)

- **Opus:** sesja główna w CT 103, implementacja kodu, plan i projekt, debugowanie, wdrożenie bez spisanych kroków, recenzja kodu, `deploy/`, `.ai/` i planów root, `host-op` plan i recenzja.
- **Sonnet:** sesja z przekazania tylko z plikami `README.md` albo tekstem w Linear, research bez decyzji projektowych, wdrożenie ze spisanymi krokami, poprawki mechaniczne CI i OKF, komentarze w Linear, recenzja PR tylko z dokumentacją (`automerge.docs_only`), weryfikatory wierszy V recenzji PR (`weryfikatory`, HOM-683), `pve-diagnoza`, przegląd poczty, klasyfikacja dokumentów.
- **Haiku:** sprawdzenie stanu przez podagenta, pytania głosowe, suchy test grafu.
- **Bez modelu:** sprawdzenia stanu (`pve-op`, `pve-diag`), kroki-polecenia, lint. **Jev** (OpenRouter): bramka poleceń i triaż poczty.
- Effort to dziś wszędzie `medium` (decyzja właściciela z 12.11).
- Gdy sesja na Sonnecie trafi na decyzję projektową albo na nieudany krok wdrożenia spoza planu, zapisuje checkpoint i przekazuje pracę Opusowi ([HOM-343](https://linear.app/pawel-linkshell-homelab/issue/HOM-343)).
- Silniejszy model to nowa informacja: krok, który nie przeszedł sprawdzianu, można na nim powtórzyć raz, z wynikiem błędu w prompcie, ale nigdy po to, żeby zastąpić FAIL recenzji na tym samym SHA ([HOM-1909](https://linear.app/pawel-linkshell-homelab/issue/HOM-1909)).
- Typ kroku, który po zmianie modelu wypada gorzej w testach regresji agentów, wraca na silniejszy ([Kontrola jakości](#kontrola-jakości)).

## Gdzie nie oszczędzamy

- Recenzja zmian w `deploy/`, `.ai/`, `.ai/platform/engine/checks/kod/`, `CLAUDE.md` i plan operacji root zostają na Opus. Recenzja z [HOM-82](https://linear.app/pawel-linkshell-homelab/issue/HOM-82) znalazła na Opus realną lukę bezpieczeństwa.
- Nie pomijamy recenzji Orca ani sprawdzeń CI.

## Zasady dla agentów

1. Krótkie sesje: przekazanie do nowej sesji po każdym etapie i gdy kontekst przekroczy ok. 150 tys. tokenów ([Przekazanie pracy agenta](../handoff/README.md)).
2. Jedna sesja w tle naraz.
3. Mniej danych w kontekście: przycinanie wyników poleceń, fragmenty plików, tylko potrzebne pola z Lineara.
4. Sprawdzenia stanu bez agenta (`pve-op`, `.ai/platform/engine/orca/kod/rejestr.py`, `pve-diag`).
5. Model według tabeli powyżej.
6. Krótkie odpowiedzi; po polsku to +39% tokenów.

## Jak ustawić model

**Model zawsze jest przypięty ([HOM-178](https://linear.app/pawel-linkshell-homelab/issue/HOM-178)).** Domyślny model CLI od 2026-11-10 to Fable 5.2 (2,5× droższy od Opus), więc nic nie polega na modelu domyślnym. `handoff` bez `--model` uruchamia Opus, `pr-review` zawsze wysyła model przebiegu, a każdy krok agentowy workflow ma `model:`. Szczegóły i polecenia: skill, sekcja „How to set the model”.

## Kontrola jakości

Po zmianie modelu agent uruchamia [testy regresji agentów](../../engine/agent-eval/kod/README.md), po merge'u także [scenariusze Clean Agent](../../engine/agent-eval/kod/README.md#scenariusze-clean-agent-hom-527) (`agent-eval-rfc`), i porównuje wynik i koszt z poprzednim przebiegiem. Jeśli krok wypada gorzej, wraca na Opus, a tabela dostaje adnotację. Co tydzień: zużycie przed i po (kafelek z [HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)).
