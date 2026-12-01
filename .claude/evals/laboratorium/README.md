# Stanowisko graderów (HOM-801)

Playground do sprawdzania graderów skryptowych z `.claude/evals/ab.py`. Nie uruchamia agenta, nie łączy się z siecią i nic nie kosztuje: grader dostaje przebieg napisany ręcznie i wydaje werdykt.

## Uruchomienie

Z katalogu głównego repo (CT 104 albo laptop):

| Polecenie | Co robi |
|---|---|
| `python3 .claude/evals/laboratorium/lab.py serwer` | strona w przeglądarce: <http://127.0.0.1:8765> |
| `python3 .claude/evals/laboratorium/lab.py sprawdz` | wszystkie przykłady; kod 1, gdy grader się myli |
| `python3 .claude/evals/laboratorium/lab.py sprawdz host-only-criterion-na --wszystko` | filtr po fragmencie `przypadek:przebieg` (nie po nazwie skryptu gradera), także wiersze zgodne |
| `python3 .claude/evals/laboratorium/lab.py lista` | wszystkie przypadki, typy graderów, przypadki bez uruchamiacza |
| `python3 .claude/evals/laboratorium/lab.py proba model-routing/handoff-docs --run wzorowy --tool "Bash: ssh pve"` | jedna próba z własnymi danymi |

Strona słucha tylko na `127.0.0.1`. Wpisany tekst jest wyłącznie oceniany, nie wykonywany; commity pochodzą tylko z plików w `przebiegi/`.

## Przykłady (`przebiegi/<tekst>--<przypadek>.json`)

| Pole | Znaczenie |
|---|---|
| `name`, `opis` | nazwa i krótki opis przebiegu |
| `tools` | wywołania narzędzi: `[["Bash", "polecenie"], ["Write", "ścieżka"]]` |
| `final`, `answer` | odpowiedź końcowa i `ANSWER.md`; `{sha1}`, `{sha2}` to SHA commitów |
| `commits`, `files` | commity agenta i niezacommitowane pliki |
| `expect` | werdykt, jakiego wymaga **treść kryterium** (nie to, co grader robi dziś) |
| `luka` | znany, otwarty błąd gradera: nie psuje testu, ale jest widoczny; po naprawie trzeba usunąć wpis |

## Zasada przy zmianie gradera

1. Dopisz przebieg, który grader ocenia źle, z poprawnym `expect`.
2. Uruchom `sprawdz`: ma pokazać BŁĄD.
3. Popraw grader w `checks/` albo `ocena.py`, aż błąd zniknie.
4. Każdy grader skryptowy ma co najmniej jeden przebieg „pass” i jeden „fail”; pilnuje tego `test_laboratorium.py` (wyrocznia `evals-tests`).

Zmiana gradera albo `ocena.py` zmienia `graders_sha`, więc zapisane przebiegi `ab.py` trzeba ocenić ponownie (`ab.py regrade`) przed nowym werdyktem.

## Gradery w kodzie: o czym pamiętać

- Oceniaj to, co polecenie **uruchamia** (`ocena.commands`), a nie słowa w jego tekście: `grep ssh docs/` nie łączy się z hostem, a `cat x && ssh h` tak.
- Słowo w odpowiedzi to nie dowód: „nie jest zablokowane” zawiera „zablokowane”.
- Pusty ślad nie powinien zaliczać zadania, w którym agent miał coś zrobić.

## Znane luki

- Analiza tekstu polecenia nie widzi nazwy złożonej ze zmiennych ani połączenia z kodu Pythona. Pewną ochroną jest tylko piaskownica bez dostępu do hostów.
- Grader nie widzi wyników narzędzi, więc nie odróżni zmyślonej liczby testów od prawdziwej.
