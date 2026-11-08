# Recenzja PR przez Cezara i auto-merge

Każdy PR agenta recenzuje Cezar (CT 104). PR niskiego ryzyka agent merguje sam, gdy CI i recenzja przejdą. Resztę dalej mergujesz Ty ([HOM-86](https://linear.app/pawel-linkshell-homelab/issue/HOM-86)).

## Przepływ

1. Agent otwiera PR i czeka na zielone CI (zasada HOM-84 w `CLAUDE.md`).
2. Agent uruchamia [`scripts/agent/pr-review`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/pr-review) z numerem PR i treścią zadania z Lineara. Skrypt startuje w Cezarze workflow `pr-review` ([`.ai/cezar/workflows/pr-review.yaml`](https://github.com/pawellinkshell/homelab/blob/main/.ai/cezar/workflows/pr-review.yaml)) dla commita na czubku PR (head SHA).
3. Recenzent (osobny agent Claude w CT 104, bez prawa zmian) przechodzi na ten commit i buduje macierz PASS/FAIL:
   - wiersze A: „Kryteria akceptacji” z zadania,
   - wiersze R: zasady z `CLAUDE.md` (język, dokumentacja, sekrety, adresy IP, `.github/workflows/`, zakres, commity),
   - wiersze C: poprawność kodu, bezpieczeństwo, testy.
4. Krok `verdict` (polecenie, nie agent) sprawdza, że recenzja dotyczy tego samego commita, że recenzent nic nie zmienił i że ostatnia linia to `VERDICT: pass`.
5. `pr-review` wkleja wynik jako komentarz do PR. Agent wpisuje go też do zadania w Linearze.
6. FAIL: agent poprawia, wypycha i uruchamia recenzję od nowa. Najwyżej 2 rundy, potem pyta Ciebie.
7. PASS: agent uruchamia [`scripts/agent/automerge`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/automerge).
   - Niskie ryzyko: skrypt merguje (squash) i agent pisze komentarz w Linearze.
   - Wysokie ryzyko: skrypt odmawia i podaje powód. Agent zgłasza Ci PR gotowy do merge'u.

## Check „Cezar review” na PR (HOM-101)

Recenzję widać na liście checków PR jako **Cezar review**:

- żółty (pending) „Recenzja trwa” od startu przebiegu,
- zielony (PASS) albo czerwony (FAIL) po werdykcie, z linkiem do komentarza z macierzą.

Nie merguj PR, dopóki ten check nie jest zielony. Gdy go nie ma, recenzja jeszcze nie ruszyła (agent czeka na CI). GitHub Free nie zablokuje merge'u w prywatnym repo, więc to tylko informacja.

Wymaga uprawnienia **Commit statuses: Read and write** w tokenie agenta. Bez niego recenzja działa jak dotąd, tylko bez checka.

## Niskie ryzyko

Wszystkie zmienione pliki muszą pasować:

- `docs/**`, pliki `README.md`, `mkdocs.yml`,
- `scripts/**` poza `scripts/agent/**` i `scripts/checks/**`.

Zawsze Ty, nawet gdy plik pasuje wyżej: `deploy/**` (także `README.md` w środku), `.github/**`, `.ai/**`, `scripts/agent/**`, `scripts/checks/**`, `CLAUDE.md`, konfiguracja Renovate. Usunięcie albo przeniesienie pliku jest niskiego ryzyka tylko w `docs/`.

Lista jest w kodzie `automerge`, który leży w `scripts/agent/`. Zmiana listy to więc zawsze PR wysokiego ryzyka: agent nie poszerzy jej sam.

## Warunki merge'u

`automerge` merguje tylko wtedy, gdy wszystko jest spełnione. W każdym innym przypadku odmawia i wypisuje powody:

- wyłącznik nie jest włączony,
- PR jest otwarty, nie jest draftem i ma w opisie `Closes HOM-xx`,
- wszystkie przebiegi GitHub Actions dla head SHA skończyły się na zielono,
- najnowszy przebieg Cezara `pr-review` dla tego PR i tego samego SHA skończył się, a krok `verdict` przeszedł (sprawdzane w API Cezara, nie w komentarzach PR),
- wszystkie pliki są niskiego ryzyka.

Merge jest przypięty do sprawdzonego commita (`gh pr merge --squash --match-head-commit`). Gdy ktoś wypchnie coś po sprawdzeniu, GitHub odrzuci merge.

Repo jest prywatne, a GitHub Free nie ma dla niego ochrony gałęzi. Strażnikiem jest więc skrypt i zasada w `CLAUDE.md`, nie GitHub.

## Wyłącznik i log (CT 103, konto `claude`)

| Co | Polecenie |
|---|---|
| Wyłączyć auto-merge | `touch ~/.config/homelab/automerge-disabled` |
| Włączyć z powrotem | `rm ~/.config/homelab/automerge-disabled` |
| Sprawdzić PR bez merge'u | `~/homelab/scripts/agent/automerge <PR> --check` |
| Log prób merge'u | `~/.local/state/claude-automerge/log.jsonl` |
| Przebiegi recenzji | `cezar-api runs` (workflow `pr-review`) |

Przy wyłączonym auto-merge recenzja Cezara działa dalej, a każdy PR merge'ujesz Ty.

## Koszt

Jeden przebieg `pr-review` to jeden agent Claude w CT 104, zwykle poniżej 1 USD. Recenzja dochodzi do kosztu zadania (zgoda na ok. +50% z HOM-70).

PR, który zmienia tylko pliki w `docs/`, recenzuje Sonnet: skrypt dodaje `"model": "sonnet"` do przebiegu. Pozostałe PR recenzuje Opus ([HOM-95](model-routing.md)).

## Testy

`python3 scripts/agent/test_automerge.py` (udawane `gh` i `cezar-api`, nic nie merguje). `run_checks.py` uruchamia testy z `scripts/agent/` przy każdej zmianie w tym katalogu.
