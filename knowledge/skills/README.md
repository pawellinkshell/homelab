# Temat: skille agentów (SKILL.md)

Jak tworzyć i utrzymywać skille agentów (Claude Code, Codex i inne narzędzia zgodne z agentskills.io). Badanie z 2026-11-28/29, zadanie HOM-739.

**Stan:** wszystkie 61 źródeł zebrane i streszczone, analiza w wersji 2.1, debata zakończona, decyzja właściciela z 2026-11-29 ([decisions/](decisions/2026-11-29-reguly-skilli.md)); wdrożenie w toku.

## Co jest gdzie

| Ścieżka | Zawartość |
|---|---|
| [raw/sources.md](raw/sources.md) | spis 61 źródeł od najstarszego (2025-12-08 → 2026-11-28) |
| `raw/artykuly/` | 37 artykułów (Medium i in.), zapisanych przez właściciela |
| `raw/filmy/` | 22 transkrypcje filmów (`.txt` z napisów YouTube, `.md` od właściciela) |
| `raw/strony/notatki.md` | notatki ze stron agentskills.io i addyosmani/agent-skills (bez kopii stron) |
| `summary/` | streszczenia źródeł po angielsku, w partiach (strony, filmy 1–2, artykuły A–D) |
| `analysis/synthesis.md` | synteza chronologiczna i przegląd skilli z `.claude/skills/` (v2.1, 2026-11-29) |
| `analysis/synthesis.json` | te same dane w JSON (źródła, okresy, reguły, przegląd, propozycja) |
| `analysis/synthesis-v1.md` | poprzednia wersja syntezy (2026-11-28), dla porównania |
| [analysis/uzycie-2026-11-29.md](analysis/uzycie-2026-11-29.md) | krok 0: użycie skilli repo w sesjach CT 103 i CT 104 (HOM-740) |
| `analysis/playground-2026-11-29.html` | playground z sesji: oś czasu, reguły do przyjęcia lub odrzucenia, propozycja wdrożenia; otwórz w przeglądarce |
| [analysis/debata-2026-11-29/](analysis/debata-2026-11-29/README.md) | debata Opus ↔ Fable: obalone tezy, 15 ustaleń, blok `claudeMd`, werdykt |
| [conclusions/reguly.md](conclusions/reguly.md) | 26 reguł-kandydatów R01–R26 z uzasadnieniem, pewnością i stanem w repo |
| [decisions/README.md](decisions/README.md) | przyjęte i odrzucone reguły; decyzja z 2026-11-29 |

## Najważniejsze wnioski

- Zalecenia przeszły od „skill to folder ładowany etapami” (koniec 2025) do „mało skilli, każdy sprawdzony testem z nim i bez niego; usuń, co nic nie zmienia; reguły, które muszą zawsze obowiązywać, wymuszaj hakami i checkami” (jesień 2026).
- Google DeepMind (2026-07-14) robi tak samo: ewaluacja obok każdego skilla, zmiana wchodzi tylko, gdy poprawia wynik; wycofany skill zostawia ewaluację.
- W repo brakuje głównie pomiaru, czy skille są używane, i zapisanych wyników porównań z/bez skilla. Narzędzie do porównań już jest (`.claude/evals/ab.py`, HOM-670); synteza v2.1 tego nie zauważyła, poprawka w debacie.
- Najlepszy nasz skill: `kryterium-test-najpierw` (9/10); najsłabszy: `model-routing` (5/10).

## Luki

- Brak luk w źródłach od v2.1: transkrypcję „Don't Ship Skills Without Evals” (Philipp Schmid, Google DeepMind, 2026-07-14) dostarczył właściciel 2026-11-29.
- Streszczenia są z drugiej ręki, a wiele źródeł powtarza te same materiały Anthropic, więc liczba źródeł zawyża niezależność. Szczegóły w `conclusions/reguly.md`, sekcja „Luki”.

## Następne kroki

Krok 0 (pomiar użycia), potem PR 1 (`ab.py` + linter), PR 2 (zmiany skilli + hook Stop dla weryfikacji), PR 3 (karta OKF `skill-authoring` + blok `claudeMd` w `deploy/claude-code/managed-settings.d/10-wspolne.json`). Szczegóły w decyzji.
