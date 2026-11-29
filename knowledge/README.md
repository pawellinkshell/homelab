# Baza wiedzy (`knowledge/`)

Miejsce na wiedzę zbieraną przy zgłębianiu tematów: źródła, streszczenia, analizy, wnioski i decyzje. Uzupełniamy ją na bieżąco, temat po temacie (HOM-739).

To nie jest dokumentacja homelabu (ta jest w `docs/`) ani karty OKF dla agentów (`.ai/okf/`). Tu trzymamy materiał roboczy i jego historię. Obowiązujące reguły trafiają do `docs/`, kart OKF albo ustawień zarządzanych dopiero przez osobny PR.

## Ukryte przed agentami

Katalog jest wyłączony z przeszukiwania przez agentów AI, żeby surowe artykuły i transkrypcje nie trafiały do ich kontekstu przy zwykłej pracy:

| Plik w katalogu głównym | Kto go czyta |
|---|---|
| `.ignore` | ripgrep, czyli wyszukiwanie Claude Code (Grep, Glob), Codex i inne narzędzia oparte na `rg` |
| `.geminiignore` | Gemini CLI |
| `.cursorignore` | Cursor |
| `.aiignore` | JetBrains AI Assistant / Junie |
| `.aiexclude` | Gemini Code Assist, Android Studio |

Karty OKF i indeksy nie linkują do `knowledge/`. Odczyt nie jest zablokowany: agent, któremu wskażesz ścieżkę (np. „dopisz źródło do `knowledge/skills`”), nadal może ją czytać i zmieniać. Wyłączenie działa tylko w narzędziach, które respektują te pliki; zwykłe `grep -r` czy `find` dalej widzą katalog.

## Układ tematu

Każdy temat to osobny katalog `knowledge/<temat>/` z tym samym układem:

| Katalog | Co zawiera |
|---|---|
| `README.md` | stan tematu, data ostatniej aktualizacji, luki |
| `raw/` | surowe dane: artykuły, transkrypcje, notatki ze stron; `raw/sources.md` to spis źródeł (data, typ, tytuł, link, plik) |
| `summary/` | streszczenia pojedynczych źródeł |
| `analysis/` | analizy przekrojowe, porównania, materiały z sesji (np. playground HTML) |
| `conclusions/` | wnioski: kandydaci na reguły z uzasadnieniem i pewnością |
| `decisions/` | co przyjęliśmy, co odrzuciliśmy i dlaczego, z datą i numerem HOM |

## Jak dodać temat albo źródła

1. Załóż zadanie HOM (etykieta `dokumentacja`), utwórz `knowledge/<temat>/` z katalogami jak wyżej.
2. Surowe pliki nazywaj `RRRR-MM-DD-krotki-tytul.md` (data publikacji źródła). Dopisz wiersz do `raw/sources.md`.
3. Streszczenie nowego źródła dopisz do `summary/`, a gdy zmienia wnioski, zaktualizuj `analysis/` i `conclusions/` i zanotuj, co się zmieniło.
4. Decyzję zapisz w `decisions/` dopiero po akceptacji właściciela.
5. Nie wrzucaj sekretów, haseł, ciasteczek ani danych z kont. Repo jest prywatne, ale artykuły z płatnych serwisów są tylko do naszego użytku.

## Tematy

| Temat | Stan |
|---|---|
| [skills](skills/README.md) | tworzenie skilli agentów (SKILL.md): 60 źródeł, 26 reguł, decyzja 2026-11-29, wdrożenie w toku |
