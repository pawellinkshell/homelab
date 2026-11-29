# Decyzja: reguły tworzenia skilli (2026-11-29, HOM-739)

Właściciel ocenił 26 reguł R01–R26 w playgroundzie z ustaleniami debaty Opus ↔ Fable ([analysis/debata-2026-11-29/](../analysis/debata-2026-11-29/README.md)). Pozostałe ustalenia debaty przyjął bez zmian.

## Gdzie właściciel zmienił ustalenia debaty

| Reguła | Debata | Decyzja właściciela | Jak to wdrażamy |
|---|---|---|---|
| R03 Granica „Nie dla …” w opisie | odłożona do pomiaru | **wdrażamy teraz** („nie zgadzam się” z odłożeniem) | PR 2: granica „Nie dla …” w opisach skilli, których zakresy się stykają (np. `writing-plans` ↔ `systematic-debugging`, `verification-before-completion` ↔ `kryterium-test-najpierw`); karta `skill-authoring` zaleca ją każdemu nowemu skillowi |
| R12 Twarde reguły w hookach | bez hooka dla `verification-before-completion` | **robimy hook**: głównym agentem jest Claude, więc to, że Codex nie ma hooków, nie jest argumentem | PR 2: hook Stop `weryfikacja-przed-koncem.py` na wzór `recenzja-przed-koncem.py` (niżej) |
| R14 Kontrakt wyjścia | nie wdrażamy | **wdrażamy** („nie zgadzam się” z odrzuceniem) | PR 2: każdy skill ma w treści stały kształt wyniku (co zwraca, jakie sekcje albo linia dowodu); tekst wyniku dla właściciela: krótkie zdania, jedna czynność na krok, jeden termin dla jednej rzeczy (w duchu ASD-STE100, źródło z 2026-10-03; nie dotyczy instrukcji w `SKILL.md`); PR 1: linter sprawdza, że opis albo treść mówi, co skill zwraca |

Interpretacja R03 i R14: „nie zgadzam się” ze statusem „odłożone” albo „nie wdrażamy” czytamy jako „wdrażamy”. Jeśli właściciel miał na myśli co innego, poprawia ten plik.

### Hook dla R12 (szkic)

- Zdarzenie Stop, tylko Claude Code (CT 103, CT 104, laptop).
- Blokuje zakończenie raz, gdy ostatnia odpowiedź twierdzi, że praca jest „gotowa”, „zielona”, „naprawiona” albo „wdrożona”, a w transkrypcji po ostatniej edycji pliku nie ma polecenia, które to dowodzi (`run_checks.py`, testy, `gh pr checks`, smoke po wdrożeniu).
- Nigdy nie więzi sesji: najwyżej jedna blokada na sesję i stan, przepuszcza przy `stop_hook_active` i przy każdym błędzie; pomija sesje Cezara.
- Testy hooka w `.claude/hooks/test_weryfikacja_przed_koncem.py`, jak przy innych hookach.
- Ryzyko z debaty zostaje: wykrywanie twierdzeń po słowach jest przybliżone. Dlatego hook tylko przypomina (jedna blokada), a nie zabrania.

## Przyjęte bez zmian

R01, R02, R04–R11, R13, R15–R26 w brzmieniu z debaty (zakres: [debata](../analysis/debata-2026-11-29/README.md), tabela „Ustalenia”). R25 zostaje jako jedno zdanie w przewodniku.

## Blok `claudeMd`

Bez zmian względem debaty (wchodzi w PR 3 z kartą OKF `skill-authoring`):

```
Skills (any `SKILL.md`):
- Write only what changes the model's behaviour or what it cannot see; fragile steps go in a script; must-hold rules go in a hook or check, not prose.
- Third-party skills: read every file, pin the commit, record source and license.
- In the `homelab` repo: read OKF card `skill-authoring` before adding or changing a skill; a change to a skill's behaviour is checked with `.claude/evals/ab.py` as that card describes (advisory).
```

## Wdrożenie

| Krok | Zawartość | PR |
|---|---|---|
| krok 0 | pomiar użycia skilli (wywołania Skill + odczyty `SKILL.md`, CT 103 i CT 104) | bez PR |
| PR 1 | `ab.py`: kryterium w testach, model per skill, skrypty zamiast sędziego, zapisane wyniki; linter ~5 błędów + check „co zwraca” (R14) | — |
| PR 2 | zmiany skilli (R03 granice, R14 kształt wyniku, R16, R24) i hook `weryfikacja-przed-koncem.py` (R12) | — |
| PR 3 | karta OKF `skill-authoring` + blok `claudeMd` w `10-wspolne.json` | — |

Numery PR uzupełniamy przy otwarciu.
