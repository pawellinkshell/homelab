# Debata Opus ↔ Fable o skillach (2026-11-29)

Opus (autor syntezy) bronił swojej oceny, Fable (effort medium, osobna sesja) ją podważał. Fable sprawdzał tezy w repo i w źródłach. Trzy rundy, pliki `0-…` do `5-…` (po angielsku). Wynik: zgoda we wszystkich punktach, trzy fakty niesprawdzone.

## Co Fable obalił

- **„Brak porównań z skillem i bez” był nieprawdą.** `.claude/evals/ab.py` (HOM-670, PR #732) już uruchamia warianty `cur` (obecny), `bez` (bez tekstu) i `slim` (odchudzony), z oceną na ślepo. Synteza stała na starszej bazie (`0b3a4a8`) i tego nie widziała. R18 i R19 to „częściowo”, a nie „brak”.
- **Evals ma 6 skilli, nie 4.** Bez evals są tylko `verification-before-completion` i `model-routing`.
- **„Mniej kontekstu” to nie korzyść.** Opisy skilli to 807 tokenów z 18,2 tys., i to w cache.
- **Tryb wywołania (`disable-model-invocation`) niewiele daje.** Większość sesji jest headless i nikt nie wpisuje slasha.
- **`model-routing` nie nadaje się do testu z/bez.** To skill „preferencji” (decyzje właściciela), bez niego agent z definicji przegra.

## Co obronił Opus

- **Przypadek „odmowa” obowiązkowy dla skilli z efektami ubocznymi** (Linear, commity). Dziś już jest spełniony.
- **Testy na modelu, który faktycznie uruchamia skill,** nie tylko na Sonnecie.
- **Linter jako reguła dla agentów na trzech hostach,** ograniczony do kilku błędów.
- **Pomiar użycia liczy też odczyty `SKILL.md`,** nie tylko wywołania narzędzia Skill.

## Ustalenia

| # | Decyzja | Dowody | Koszt | Czas właściciela |
|---|---|---|---|---|
| 0 | Najpierw policzyć użycie skilli (wywołania + odczyty `SKILL.md`, CT 103 i CT 104, bez sesji, które edytują skille) | mocne | ~0 | brak |
| 1 | Rozbudować `ab.py`, bez nowego narzędzia; wyniki commitować z SHA skilla i modelem | mocne | niski | PR 1 |
| 2 | `kryterium-test-najpierw` w `ab.py`; 2–3 przypadki dla `verification`; 1–2 przypadki regresji dla `model-routing` | mocne | niski | PR 1 |
| 3 | Bez osobnego testu wyzwalania; ocenia się wynik zadania, kolumna „skill użyty”; ≥1 „odmowa” dla skilli z efektami | średnio-mocne | ~0 | brak |
| 4 | Testować tylko zmieniony skill, 2 próby, wynik doradczy, bez Codexa | mocne | ograniczony | brak |
| 5 | Model w `ab.py` per skill (ten, który go uruchamia); oba modele tylko przy usuwaniu skilla albo zmianie modelu domyślnego | średnie | ~połowa mniej | brak |
| 6 | Deterministyczne kryteria oceny jako skrypty, sędzia LLM tylko do oceny jakości | średnio-mocne | obniża każdy przebieg | PR 1 |
| 7 | `model-routing`: bez A/B; jedno źródło prawdy; linie 64–68 do Lineara | mocne | niski | PR 2 |
| 8 | `verification`: `cur`/`slim`/`bez`, reguła decyzji zapisana przed przebiegami | średnie | ~18 przebiegów | PR 2 |
| 9 | Remis: przy skracaniu wygrywa krótszy tekst; usunięcie skilla tylko przy małym użyciu; dodany tekst odpada. Wygrana = żaden przypadek gorszy i ≥1 kryterium lepsze w obu próbach | średnie (rozumowanie) | brak | brak |
| 10 | Test „czy model już to umie” najpierw na 3 adaptacjach Superpowers; evals zostają po usunięciu skilla; SHA PR w decyzjach, bez tagów | średnie | umiarkowany | PR 2 |
| 11 | Linter tylko z błędami (~5 checków); „Nie dla …” tylko po zaobserwowanym błędnym włączeniu | średnie | niski | PR 1 |
| 12 | Tryb wywołania: jedno zdanie w przewodniku | mocne | ~0 | brak |
| 13 | Blok `claudeMd` 4-liniowy (niżej); w jednym PR z kartą OKF `skill-authoring`, po PR 1 | mocne | kontekst na 3 hostach | PR 3 |
| 14 | Nie wdrażamy: scalania zależnego od wyniku evals, kwot 5+5, narzędzi z rynków skilli, stałego rytmu przeglądów | średnie | oszczędność | brak |

Proponowany blok `claudeMd`:

```
Skills (any `SKILL.md`):
- Write only what changes the model's behaviour or what it cannot see; fragile steps go in a script; must-hold rules go in a hook or check, not prose.
- Third-party skills: read every file, pin the commit, record source and license.
- In the `homelab` repo: read OKF card `skill-authoring` before adding or changing a skill; a change to a skill's behaviour is checked with `.claude/evals/ab.py` as that card describes (advisory).
```

## Niesprawdzone

- Czy błędny frontmatter naprawdę po cichu wyłącza skill.
- Jakie transkrypcje sesji są na CT 104 (do pomiaru użycia).
- Czy wyniki przebiegów HOM-670 leżą jeszcze w `~/instr-eval` na CT 104. Jeśli tak, część testów jest już opłacona.

## Werdykt

- **Najpierw:** policzyć użycie skilli i scalić PR 1 (`ab.py`: kryterium, model per skill, skrypty zamiast sędziego, zapisane wyniki). Tanie, jeden merge, reszta od tego zależy.
- **Nie robić:** usuwać ani przepisywać skilli na podstawie statycznych ocen (5/10, 6/10) albo liczby źródeł. Skill zmienia się dopiero po własnym wyniku z/bez, przy regule remisu spisanej przed przebiegami.
