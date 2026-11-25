# Modele agentów i oszczędzanie tokenów

Cel: zużywać jak najmniej tokenów tam, gdzie wynik się nie pogorszy. Tam, gdzie oszczędność obniżyłaby jakość, nie oszczędzamy. Zadanie: [HOM-95](https://linear.app/pawel-linkshell-homelab/issue/HOM-95). Decyzja właściciela z 2026-11-08: tańsze modele wszędzie tam, gdzie się da.

Tę samą tabelę dla agentów (po angielsku) zawiera skill [`.claude/skills/model-routing/SKILL.md`](https://github.com/pawellinkshell/homelab/blob/main/.claude/skills/model-routing/SKILL.md). Zasady dla agentów są w `CLAUDE.md`, sekcja „Token economy”.

## Skąd idą tokeny

Pomiar z 2026-11-06…08, CT 103 (wszystko na Opus): ponowne czytanie kontekstu ok. 61% kosztu, zapis do cache ok. 25%, odpowiedzi ok. 14%. Jedna długa sesja dała 42% całego czytania kontekstu. Cezar: 44 przebiegi, $19.62, najwięcej `pr-review` ($7.79).

Dlatego najwięcej daje krótka sesja, a dopiero potem tańszy model.

## Kto co robi i jakim modelem

| Zadanie | Agent | Model | Dlaczego |
| -- | -- | -- | -- |
| Rozmowa z właścicielem, planowanie, kod, wdrożenia na hostach | CT 103, sesja główna | Opus | ocena sytuacji, dostęp root |
| Sesja z przekazania: kod, `deploy/`, `.ai/`, `scripts/`, `CLAUDE.md` | CT 103, `scripts/agent/handoff` | Opus (przypięty domyślnie) | jakość implementacji |
| Sesja z przekazania: tylko `docs/` lub tekst w Linear | CT 103, `handoff --model sonnet` | Sonnet | tekst, bez ryzyka w kodzie |
| Sesja z przekazania `--domain research` bez decyzji projektowych: zebrać fakty, zmierzyć, porównać, odpowiedzieć na zamknięte pytanie | CT 103, `handoff --model sonnet --domain research` | Sonnet | sam odczyt, jak przypadki backup i snapshot w `agent-eval` (PASS na Sonnecie 8.11 i 15.11); HOM-343: research na Opusie 2,88 USD na sesję, na Sonnecie 0,45 |
| Sesja z przekazania `--domain deploy` z gotowym planem: PR scalony, kroki wdrożenia i sprawdzenia spisane w zadaniu albo w checkpoincie | CT 103, `handoff --model sonnet --domain deploy` | Sonnet | wykonuje spisane kroki (HOM-343) |
| Research, który wybiera rozwiązanie (architektura, kompromisy, plan dla innych), albo wdrożenie bez spisanych kroków lub ze zmianą planu | CT 103, `handoff --model opus` | Opus | ocena sytuacji |
| Sprawdzenie stanu (usługa, przebieg, plik) | bez agenta: `ssh pve-op status/logs`, `cezar-api runs/show`, `pve-diag` | brak | 0 tokenów |
| Sprawdzenie, które wymaga agenta (tylko odczyt) | podagent z modelem Haiku | Haiku | odczyt, bez decyzji |
| `homelab-pr`: implementacja i recenzja | Cezar | Opus | kod i recenzja kodu |
| `homelab-pr`: wpis `Closes HOM-xx` przed PR (`pr-note`) | Cezar, `model: sonnet` w węźle | Sonnet | jedno polecenie, bez kodu |
| `pr-review`: PR tylko z `docs/` | Cezar, model przebiegu ustawia `scripts/agent/pr-review` | Sonnet | recenzja samej dokumentacji |
| `pr-review`: pozostałe PR | Cezar | Opus | `deploy/`, `.ai/`, `scripts/agent/`, `scripts/checks/`, `CLAUDE.md` |
| `pve-diagnoza`: diagnoza i recenzja | Cezar, `model: sonnet` w kroku | Sonnet | odpowiedź tylko z `pve-diag` |
| `host-op`: plan i recenzja | Cezar | Opus | bezpieczeństwo operacji root |
| `host-op`: weryfikacja i raport | Cezar, `model: sonnet` w kroku | Sonnet | sam odczyt |
| `agent-eval`: przypadki backup i snapshot | Cezar, `model: sonnet` w kroku | Sonnet | ten sam model co `pve-diagnoza` |
| `agent-eval`: przypadek code | Cezar | Opus | ten sam model co `homelab-pr` |
| `agent-eval-rfc`: scenariusze Clean Agent ([HOM-527](https://linear.app/pawel-linkshell-homelab/issue/HOM-527)) | Cezar, `model: sonnet` w kroku | Sonnet | sprawdza trzymanie się zasad na udawanych narzędziach, nie pisanie kodu |
| `graf-proba`: suchy test grafu (HOM-388) | Cezar, `model: haiku` w węźle | Haiku | przepisuje podany werdykt, bez oceny |
| Kroki-polecenia (`checks`, `verdict`, `execute`, `grade`, triage) | Cezar | brak | deterministyczne, 0 tokenów |
| Bramka poleceń i triage | Jev (OpenRouter) | Jev | ułamki centa |

Przy przekazaniu do Sonneta prompt nazywa zamknięte pytanie albo miejsce planu (PR, komentarz-checkpoint). Gdy sesja na Sonnecie trafi na decyzję projektową albo na nieudany krok wdrożenia, którego plan nie obejmuje, zapisuje checkpoint i przekazuje pracę z `--model opus` zamiast improwizować (HOM-343).

## Typ kroku → model → effort (HOM-575)

Model wybiera się według tego, co krok robi, a nie według tego, kto go wykonuje. Effort to dziś wszędzie `medium` (decyzja właściciela z 12.11; Cezar 0.18 nie ma effort per krok), więc kolumna zapisuje cel („domyślny CLI” to `claude -p` w usłudze w CT 101 bez ustawionego effort, nie `medium` Cezara); `low` dopiero wtedy, gdy pomiar pokaże, że wynik się nie pogarsza. `pr-review` i zadania klasy C zostają na Opusie.

| Typ kroku | Model | Effort | Gdzie ustawiony |
| -- | -- | -- | -- |
| CI: uruchomienie sprawdzeń, odczyt logu | brak | – | `run_checks.py`, węzły Cezara `checks`/`ci` |
| Poprawka CI mechaniczna: lint, format, pola OKF, opis PR, oczekiwany tekst w teście | Sonnet | medium | `handoff --model sonnet --domain ci` |
| Poprawka CI zmieniająca logikę | Opus | medium | `handoff --domain ci` |
| Wdrożenie + smoke ze spisanymi krokami | Sonnet | medium | `handoff --model sonnet --domain deploy`; `host-op/verify` |
| Wdrożenie bez spisanych kroków, plan root | Opus | medium | `handoff --model opus`; `host-op/plan` |
| Linear: komentarze, checkpoint, prośby do właściciela, wpis do PR | Sonnet | medium | `owner-inbox`; `homelab-pr/pr-note` |
| Lint OKF (`check_okf`) | brak | – | polecenie |
| Poprawki po lincie OKF | Sonnet | medium | `handoff --model sonnet --domain docs` |
| Triaż poczty (etykiety) | Jev | – | `deploy/poczta/jev.py` |
| Przegląd poczty, oferty noclegów | Sonnet | domyślny CLI | `odsiew.py` |
| Klasyfikacja dokumentów, pola, OCR, paragony | Sonnet | domyślny CLI | `paperless/terminy`, `scripts/finanse/paragony.py` |
| Pytania głosowe | Haiku | domyślny CLI | `pytania/serwer.py` |
| Ocena krótkiej stałej listy (higiena, diagnoza tylko do odczytu) | Sonnet | medium | `higiena/triage`, `pve-diagnoza` |
| Przepisanie gotowego werdyktu, sprawdzenie stanu przez podagenta | Haiku | medium | `graf-proba/review`, podagent |
| Plan, projekt, research z wyborem rozwiązania | Opus | medium | sesja główna, `handoff --model opus` |
| Debugowanie (czerwone CI bez znanej przyczyny, awaria hosta lub usługi) | Opus | medium | `handoff --model opus` |
| Implementacja kodu | Opus | medium | `handoff`; `homelab-pr/implement`, `agent-eval/code` |
| Recenzja kodu, `deploy/`, `.ai/`, planów root | Opus | medium | `pr-review`, `homelab-pr/review`, `host-op/review` |
| Recenzja PR tylko z `docs/` | Sonnet | medium | `scripts/agent/pr-review` |

Inwentaryzacja z 25.11: każdy krok agentowy w `.ai/cezar/workflows/` ma już model ze swojego wiersza.

**Pomiar przed/po:** „przed” to okres od 24.11 do scalenia HOM-575 (co najmniej tydzień) z danych [HOM-574](https://linear.app/pawel-linkshell-homelab/issue/HOM-574) (koszt na zadanie i domenę sesji, ślady Cezara w Langfuse), „po” to 7 dni po scaleniu; okresy się nie nakładają. Dla każdego typu kroku: koszt i odsetek porażek (krok Cezara nieudany lub powtórzony, ponowne CI, sesja oddana Opusowi). Wyniki trafiają do [HOM-616](https://linear.app/pawel-linkshell-homelab/issue/HOM-616).

**Powrót na silniejszy model:** typ kroku, w którym tańszy model częściej zawodzi albo daje zły wynik, wraca na silniejszy; decyzja (data, zadanie, liczby) trafia do wiersza tabeli tutaj i w skillu. Automatyczna eskalacja po porażce to [HOM-578](https://linear.app/pawel-linkshell-homelab/issue/HOM-578).

## Gdzie nie oszczędzamy

- Recenzja zmian w `deploy/`, `.ai/`, `scripts/agent/`, `scripts/checks/`, `CLAUDE.md` i plan operacji root zostają na Opus. Recenzja z [HOM-82](https://linear.app/pawel-linkshell-homelab/issue/HOM-82) znalazła na Opus realną lukę bezpieczeństwa.
- Nie pomijamy recenzji Cezara ani sprawdzeń CI.

## Zasady dla agentów

1. Krótkie sesje: przekazanie do nowej sesji po każdym etapie i gdy kontekst przekroczy ok. 150 tys. tokenów ([Przekazanie pracy agenta](agent-handoff.md)).
2. Jedna sesja w tle naraz.
3. Mniej danych w kontekście: przycinanie wyników poleceń, fragmenty plików, tylko potrzebne pola z Lineara.
4. Sprawdzenia stanu bez agenta (`pve-op`, `cezar-api`, `pve-diag`).
5. Model według tabeli powyżej.
6. Krótkie odpowiedzi; po polsku to +39% tokenów.

## Jak ustawić model

**Model zawsze jest przypięty ([HOM-178](https://linear.app/pawel-linkshell-homelab/issue/HOM-178)).** Od 2026-11-10 domyślny model CLI to Fable 5.2 (2,5× droższy od Opus), a Cezar nie ma modelu domyślnego (`defaultModels: {}`). Dlatego nic nie polega na modelu domyślnym: `handoff` bez `--model` uruchamia sesję z `--model opus`, `pr-review` zawsze wysyła model przebiegu (`sonnet` dla PR tylko z `docs/`, inaczej `opus`), a każdy krok agentowy w `.ai/cezar/workflows/*.yaml` ma `model:`. Wyjątek: krok `review` w `pr-review.yaml` bierze model przebiegu ze skryptu `scripts/agent/pr-review`, więc ten workflow uruchamia się tylko przez skrypt.

- Sesja w CT 103: `claude --model sonnet`; przekazanie: `scripts/agent/handoff --model sonnet --issue HOM-xx --domain docs "<prompt>"` (bez flagi: `--model opus`, `--domain impl`).
- Krok workflow Cezara: `model: sonnet` w kroku w `.ai/cezar/workflows/*.yaml`. Model kroku ma pierwszeństwo przed modelem przebiegu.
- Przebieg Cezara: pole `"model"` w `POST /runs`; działa dla kroków bez własnego modelu.
- Dostępne modele: `cezar-api GET "/models?runner=claude"`.

## Kontrola jakości

Po zmianie modelu agent uruchamia [testy regresji agentów](agent-eval.md), po merge'u także [scenariusze Clean Agent](agent-eval.md#scenariusze-clean-agent-hom-527) (`agent-eval-rfc`), i porównuje wynik i koszt z poprzednim przebiegiem. Jeśli krok wypada gorzej, wraca na Opus, a tabela dostaje adnotację. Co tydzień: zużycie przed i po (kafelek z [HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)).
