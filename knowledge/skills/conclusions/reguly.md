# Wnioski: reguły tworzenia skilli (R01–R26)

Wygenerowane z `analysis/synthesis.json` (wersja 2.1, 2026-11-29). To kandydaci na reguły; które przyjęliśmy, zapisuje `decisions/`.

**Korekta po debacie (2026-11-29, `analysis/debata-2026-11-29/`):** R18 i R19 to „częściowo”, nie „brak”: `.claude/evals/ab.py` (HOM-670) już porównuje warianty z/bez skilla. Evals ma 6 skilli, nie 4.

Pewność: `high`/`medium`/`low`. „Stan w repo” na bazie `0b3a4a8`.

## R01. Frontmatter zgodny ze specyfikacją: name 1–64 znaki, małe litery, cyfry, myślniki, równy nazwie folderu; description 1–1024 znaki; plik dokładnie SKILL.md; dodatkowe klucze tylko tam, gdzie powierzchnia je przyjmuje.

- **Dlaczego:** Od tego zależy wykrywanie; API odrzuca klucze tylko z Claude Code.
- **Pewność:** high; **da się wymusić checkiem:** tak; **źródeł:** 8
- **Stan w repo:** częściowo — .claude/skills/*/SKILL.md:2 nazwy zgodne z folderami; scripts/checks/ nie ma żadnego sprawdzenia skilli
- **Co poprawić:** Dodać scripts/checks/check_skills.py (S01–S03) do run_checks.py.
- **Źródła:** Agent Skills Specification (2026-11-28); addyosmani/agent-skills (2026-11-28); 5 Best Practices for Agent Skills (IBM, 2026-08-10); Part 12 (2026-11-10); How I Measure the Quality of an Agent Skill (~2026-11-25); How to Build Reliable AI Agent Skills (2026-10-27); Learn How to Write Effective Agent Skills (2026-05-15); Agent Skills Are Dependencies Now (2026-11-17)

## R02. Opis mówi co robi i kiedy użyć, słowami użytkownika (także po polsku), w trzeciej osobie, słowa wyzwalające na początku.

- **Dlaczego:** Przy starcie ładuje się tylko nazwa i opis; to cały mechanizm wyboru skilla (etykieta na skrzynce z narzędziami); treść czyta się dopiero po wyborze.
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 17
- **Stan w repo:** częściowo — dobre: okf/SKILL.md:3, systematic-debugging/SKILL.md:3, writing-plans/SKILL.md:3; słabe: verification-before-completion/SKILL.md:3 (brak co i polskich fraz), frontend-design/SKILL.md:3 (brak kiedy)
- **Co poprawić:** Przepisać opis verification-before-completion; frontend-design to kopia dostawcy, zostawić.
- **Źródła:** Agent Skills Specification; addyosmani/agent-skills; The Complete Guide to Building Skills for Claude (2026-02-11); Nate Herk (2026-02-27); IBM 5 Best Practices (2026-08-10); Shailesh Sharma (2026-09-06); 5 Best Practices (2026-10-27); RoboNuggets 10 NEW Rules (2026-10-05); 4 Habits (2026-11-08); Skills Never Fire (2026-11-09); How to Build AI Agent Skills That Work (2026-11-10); Part 12 (2026-11-10); Hype Kevin Uber (2026-11-27); Santosh Shinde (~2026-11-25); Nate Herk Codex Skills (2026-09-19); Anthropic's Engineers Stopped Building AI Agents (2026-11-23); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R03. Opis ma granicę negatywną (Nie dla …), gdy istnieje skill sąsiedni lub częsty prawie-trafiony prompt.

- **Dlaczego:** Skill załadowany niepotrzebnie potrafi pogorszyć wynik.
- **Pewność:** medium; **da się wymusić checkiem:** nie; **źródeł:** 7
- **Stan w repo:** częściowo — tylko writing-plans/SKILL.md:3 (Not for a one-file fix) i linear-triaz/SKILL.md:3
- **Co poprawić:** Dopisać Nie dla … w okf, systematic-debugging, verification-before-completion, model-routing.
- **Źródła:** The Complete Guide (2026-02-11); Shailesh Sharma (2026-09-06); Stop Repeating Prompts (~2026-10-23); Skills Never Fire (2026-11-09); 4-Stage Code Health (2026-11-19); NVIDIA SkillEvaluator (2026-11-16); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R04. Opis lekko nachalny (modele częściej nie włączają skilla niż włączają za często), bez upychania słów kluczowych.

- **Dlaczego:** Brak wyzwolenia to najczęstsza awaria.
- **Pewność:** medium; **da się wymusić checkiem:** nie; **źródeł:** 3
- **Stan w repo:** spełnione — writing-plans/SKILL.md:3 even if Linear is not named; kryterium-test-najpierw/SKILL.md:3 even if they only say „zrób A2”
- **Co poprawić:** Brak.
- **Źródła:** IBM 5 Best Practices (2026-08-10); How to Build AI Agent Skills That Work (2026-11-10); Why Skills Matter (2026-07-10)

## R05. SKILL.md poniżej 500 linii (~5k tokenów); rzeczy niezbędne w pierwszych ~100 liniach.

- **Dlaczego:** Długie pliki gubią środek; modele czytają częściowo; mały SKILL.md łatwiej utrzymać i audytować. Limit 500 linii ma wysoką pewność. Sprzeczność: Simon Scrapes (2026-10-01) przywołuje dawną regułę < 200 linii, ale sam podaje 500 jak specyfikacja; Missing Manual i Ben AI mówią tylko jak najmniej, bez liczby. Teza o czytaniu ok. 100 pierwszych linii ma 3 źródła, ale żadne nie jest pierwotne; pewność niska.
- **Pewność:** high; **da się wymusić checkiem:** tak; **źródeł:** 15
- **Stan w repo:** spełnione — najdłuższy model-routing/SKILL.md ma 86 linii; brak sprawdzenia
- **Co poprawić:** Linter: błąd > 500, ostrzeżenie > 150 linii.
- **Źródła:** Agent Skills Specification; addyosmani/agent-skills; Nate Herk (2026-02-27); IBM 5 Best Practices; Shailesh Sharma; How to Build AI Agent Skills That Work; Part 12; RoboNuggets 10 NEW Rules; 3 NEW Rules (2026-11-01); Hype Kevin Uber; Santosh Shinde; Everything You Know About Skills IS OUTDATED (2026-10-01); Building Great Agent Skills: The Missing Manual (2026-06-29); How to Actually Build Claude Skills like a Pro (2026-07-18); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R06. Referencje jeden poziom w głąb, linkowane z SKILL.md jako czytaj X, gdy Y; reguły potrzebne przed decyzją zostają w SKILL.md; spis treści w plikach > 100 linii.

- **Dlaczego:** Zagnieżdżone referencje są czytane częściowo albo wcale. Referencja podana w kroku, który jej potrzebuje, poprawia wynik; materiał tylko dla jednej gałęzi nie powinien zajmować SKILL.md. Spis treści pozwala przeskoczyć do sekcji w długim pliku.
- **Pewność:** high; **da się wymusić checkiem:** tak; **źródeł:** 13
- **Stan w repo:** częściowo — okf/SKILL.md:10 warunkowy link (dobrze); linear-triaz/SKILL.md:9-10 łańcuch dwóch skoków; najdłuższa referencja ma 60 linii (.ai/orca/boty/homelab/skills/linear-triaz/references/kryteria.md), więc wymóg spisu treści dziś nie dotyczy żadnego pliku
- **Co poprawić:** Opisać wyjątek dla opakowania albo linkować kryteria.md bezpośrednio.
- **Źródła:** Agent Skills Specification; addyosmani/agent-skills; Shailesh Sharma; Stop Repeating Prompts; Writing Better Agent Skills (2026-10-28); Part 12; RoboNuggets 10 NEW Rules; 3 NEW Rules; Everything You Know About Skills IS OUTDATED (2026-10-01); Building Great Agent Skills: The Missing Manual (2026-06-29); How to Actually Build Claude Skills like a Pro (2026-07-18); Ben AI 8 New Rules (2026-10-06); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R07. Nie pisz oczywistości; pisz tylko to, co zmienia domyślne zachowanie modelu lub czego model nie widzi; przycinaj po zmianie modelu.

- **Dlaczego:** Marnowany kontekst; nowe modele same znają ogólne rady, a przesadnie nakazowe instrukcje potrafią obniżyć ich wynik (hobbling). Praktyczna miara: test usunięcia, czyli czy zachowanie zmieni się po skasowaniu tekstu; jeśli nie, to no-op. Skille pisane przez AI są szczególnie podatne na wypełniacz.
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 13
- **Stan w repo:** częściowo — model-routing/SKILL.md:64-68 proza o stanie i pomiarach, szybko się zestarzeje; verification-before-completion dubluje regułę rzetelnego raportowania z CLAUDE.md (kandydat do testu usunięcia)
- **Co poprawić:** Przenieść stan do Linear lub karty OKF; przy przeglądzie skilla stosować test usunięcia do każdego akapitu; po zmianie modelu uruchomić /doctor prompt-audit.
- **Źródła:** 9 Tips (2026-05-17); IBM 5 Best Practices; RoboNuggets 6 NEW Rules (2026-08-03); RoboNuggets 10 NEW Rules; Lydia Hallie (2026-11-12); RoboNuggets NEW rules (2026-11-24); Hype Kevin Uber; Are Agent Skills Overrated (2026-11-07); Building Great Agent Skills: The Missing Manual (2026-06-29); Everything You Know About Skills IS OUTDATED (2026-10-01); Anthropic's Engineers Stopped Building AI Agents (2026-11-23); How to Actually Build Claude Skills like a Pro (2026-07-18); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R08. Sekcja gotchas z realnych porażek; każda reguła ma ślad do porażki; przyczyna potwierdzona, zanim reguła zostanie na stałe.

- **Dlaczego:** Najcenniejsza treść; reguły na zapas stają się szumem. Wariant z 2026-10-01: gdy wynik łamie regułę jeszcze niezapisaną, model proponuje ją na końcu przebiegu, a właściciel zatwierdza.
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 8
- **Stan w repo:** częściowo — systematic-debugging/SKILL.md:12-18 i writing-plans/SKILL.md:12-17 to faktycznie gotchas; okf, verification, model-routing bez
- **Co poprawić:** Nazwać sekcję Gotchas; zasilać z FAIL-i pr-review i pamięci poprawek.
- **Źródła:** 9 Tips; IBM 5 Best Practices; Shailesh Sharma; 5 Best Practices (2026-10-27); Writing Better Agent Skills; The Skill Engineering Playbook (2026-11-17); 4 Habits; Everything You Know About Skills IS OUTDATED (2026-10-01)

## R09. Skill z prawdziwej ekspertyzy (zrób zadanie, wyciągnij poprawki, runbooki, uwagi z review), nie z generowanego tekstu.

- **Dlaczego:** Generowane treści dają ogólniki. Twórcy w 2026 zgodnie: najlepsza ścieżka to wykonać zadanie z modelem, poprawić je i dopiero wtedy zamienić na skill (albo nagrać ekran z komentarzem, albo odtworzyć kroki od dobrego wyniku); skill z jednego promptu jest najgorszy. Spór: Jay E (2026-11-23) zaleca skill-creator jako domyślny start; tu tylko jako rusztowanie.
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 12
- **Stan w repo:** spełnione — NOTICE-superpowers.md:3 adaptacje z homelabowymi szczegółami; kryterium-test-najpierw/SKILL.md:10 z workflow repo
- **Co poprawić:** Brak.
- **Źródła:** IBM 5 Best Practices; Shailesh Sharma; 5 Best Practices; Writing Better Agent Skills; Nate Herk; The Complete Guide; How to Actually Build Claude Skills like a Pro (2026-07-18); Building Claude Skills Just Got 10x Easier (2026-08-26); Nate Herk Codex Skills (2026-09-19); Ben AI 8 New Rules (2026-10-06); Anthropic's Engineers Stopped Building AI Agents (2026-11-23); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R10. Rygor dobrany do kruchości kroku: cel dla osądu, szablon dla średnich, dokładne polecenie dla kruchych; jeden wariant domyślny, nie menu.

- **Dlaczego:** Nadmierne sterowanie szkodzi nowym modelom, za mało szkodzi przy kruchych krokach. Test: co się stanie, jeśli model zrobi to inaczej? Swoboda niska zwykle oznacza skrypt; jeden skill może mieszać poziomy.
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 11
- **Stan w repo:** spełnione — kryterium-test-najpierw/SKILL.md:24-27 ściśle przy dowodach; writing-plans/SKILL.md:19 dopasuj plan do zmiany
- **Co poprawić:** Brak.
- **Źródła:** The Complete Guide; 9 Tips; IBM 5 Best Practices; How to Build AI Agent Skills That Work; Part 12; RoboNuggets 10 NEW Rules; 3 NEW Rules; Writing Better Agent Skills; Nate Herk Codex Skills (2026-09-19); Everything You Know About Skills IS OUTDATED (2026-10-01); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R11. Kroki dokładne i kruche w skrypcie, który skill każe uruchomić; skrypt bez zbędnych zależności, z czytelnymi błędami, krótkim wyjściem i testami.

- **Dlaczego:** Deterministyczność; kod skryptu nie zajmuje kontekstu; skrypt wyrównuje też różnice między modelami (gdy słabszy model pomija krok, skryptuj go).
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 13
- **Stan w repo:** spełnione — okf/SKILL.md:9 scripts/okf/service_facts.py; kryterium-test-najpierw/SKILL.md:10 scripts/agent/kryteria-dowody; writing-plans/SKILL.md:16 .ai/platform/services/smoke/kod/wdroz.py
- **Co poprawić:** Brak.
- **Źródła:** Don't Build Agents, Build Skills Instead (2025-12-08); Agent Skills Specification; addyosmani/agent-skills; IBM 5 Best Practices; Shailesh Sharma; 5 Best Practices; Writing Better Agent Skills; Part 12; 4 Habits; Hype Kevin Uber; Authoring k6 Tests (2026-04-10); Everything You Know About Skills IS OUTDATED (2026-10-01); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R12. Reguły, które muszą zawsze obowiązywać, w hookach, uprawnieniach, checkach lub CI, nie w prozie; bez wyróżnień wielkimi literami.

- **Dlaczego:** Proza jest tylko radą; wielkie litery i numerowane nakazy pomagały starszym modelom, a nowym pogarszają wynik.
- **Pewność:** high; **da się wymusić checkiem:** tak; **źródeł:** 9
- **Stan w repo:** częściowo — egzekwowane: check_okf.py, check_pr_ci_claim.py, check_stopka.py; tylko proza: verification-before-completion/SKILL.md:12-17, kryterium-test-najpierw/SKILL.md:27, systematic-debugging/SKILL.md:17; 0 słów CAPS
- **Co poprawić:** Rozważyć hook Stop dla deklaracji gotowe/zielone bez świeżego run_checks; linter ostrzega o CAPS.
- **Źródła:** Lydia Hallie; RoboNuggets 10 NEW Rules; From 98% to 100% (~2026-11-20); Writing Better Agent Skills; Part 12; Hype Kevin Uber; Stop Repeating Prompts; RoboNuggets NEW rules (2026-11-24); Everything You Know About Skills IS OUTDATED (2026-10-01)

## R13. Procesy wieloetapowe: lista kroków, pętla sprawdź–popraw–sprawdź, limit prób, dozwolony status zablokowane.

- **Dlaczego:** Zapobiega pętlom i udawanemu sukcesowi. Lista do skopiowania i odhaczania z regułą powrotu (wróć do kroku 3) nie pozwala odhaczyć nieudanego kroku.
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 9
- **Stan w repo:** spełnione — kryterium-test-najpierw/SKILL.md:12-30 kroki, limit 3, zablokowane; systematic-debugging/SKILL.md:17
- **Co poprawić:** Brak.
- **Źródła:** The Complete Guide; 3 NEW Rules; RoboNuggets 10 NEW Rules; Part 12; Authoring k6 Tests; 4 Habits; From 98% to 100%; Everything You Know About Skills IS OUTDATED (2026-10-01); Nate Herk Codex Skills (2026-09-19)

## R14. Kontrakt wyjścia: stałe sekcje, linia statusu, schemat, gdy czyta to maszyna.

- **Dlaczego:** Odbiorcy i oceniający potrzebują stabilnego wyniku.
- **Pewność:** medium; **da się wymusić checkiem:** nie; **źródeł:** 6
- **Stan w repo:** częściowo — kryterium-test-najpierw/SKILL.md:38-47 szablon; pozostałe opisują wynik tylko w opisie
- **Co poprawić:** Dodać krótką sekcję Wynik w systematic-debugging i writing-plans.
- **Źródła:** Writing Better Agent Skills; Why Skills Matter; Stop Repeating Prompts; addyosmani/agent-skills; Matt Pocock workflow (2026-11-16); Nate Herk Codex Skills (2026-09-19, raport QA jako dowód)

## R15. Jeden skill, jedno zadanie; bez nakładających się opisów; mały katalog; wyłączać nieużywane.

- **Dlaczego:** Każdy opis stale zajmuje kontekst (100 skilli = 100 opisów w każdym zapytaniu); nakładanie myli wybór; długi czat gubi instrukcje (context rot), więc małe skille łączy się w łańcuch. Podział kroków na osobne skille ukrywa dalszy cel i zwiększa staranność na bieżącym kroku (Missing Manual, anegdota).
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 15
- **Stan w repo:** spełnione — 8 skilli projektu; deploy/claude-code/managed-settings.d/10-wspolne.json:2-10 wyłącza 6 wbudowanych i synchronizację claude.ai
- **Co poprawić:** Heurystyka nakładania opisów w linterze.
- **Źródła:** Why Skills Matter; 4 Habits; Writing Better Agent Skills; Your Agents Skills Are Dependencies (~2026-11-26); 9 Tips; The Complete Guide; NVIDIA SkillEvaluator; The Skill Engineering Playbook; addyosmani/agent-skills; Building Great Agent Skills: The Missing Manual (2026-06-29); How to Actually Build Claude Skills like a Pro (2026-07-18); Building Claude Skills Just Got 10x Easier (2026-08-26); Nate Herk Codex Skills (2026-09-19); Ben AI 8 New Rules (2026-10-06); Anthropic Just Shipped Claude 2.0 (2026-10-28)

## R16. Jedno źródło prawdy: fakt w jednym miejscu, reszta linkuje.

- **Dlaczego:** Nieaktualne kopie wygrywają z poprawnymi; duplikacja to pierwsza z trzech awarii przy przycinaniu (Missing Manual).
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 6
- **Stan w repo:** częściowo — model-routing/SKILL.md:9 każe utrzymywać dwie kopie z docs/model-routing.md
- **Co poprawić:** Skill jako jedyne źródło po angielsku; docs streszcza i linkuje.
- **Źródła:** The Skill Engineering Playbook; Part 12; addyosmani/agent-skills; RoboNuggets 6 NEW Rules; Stop Repeating Prompts; Building Great Agent Skills: The Missing Manual (2026-06-29)

## R17. Testy wyzwalania: ≥3 prompty, które powinny włączyć skill, ≥2 prawie-trafione, które nie powinny; świeże sesje; ≥3 przebiegi; podział na dostrajanie i sprawdzenie.

- **Dlaczego:** Skill, który się nie włącza, jest bezużyteczny; podanie nazwy skilla omija wykrywanie. Skill model-invoked bywa pominięty mimo idealnego dopasowania, dlatego trzeba testować samo wywołanie (dotyczy tylko skilli wywoływanych przez model, zob. R25).
- **Pewność:** high; **da się wymusić checkiem:** tak; **źródeł:** 11
- **Stan w repo:** częściowo — evals dla 4 z 8 skilli projektu; jedyny przypadek negatywny writing-plans/evals/literowka-bez-planu; brak pomiaru odsetka wyzwoleń i brak uruchamiacza
- **Co poprawić:** evals/triggers.yaml w każdym skillu i uruchamiacz scripts/agent/skill-trigger-eval.
- **Źródła:** The Complete Guide; Simon Scrapes (2026-03-13); Skills Never Fire; 4 Habits; 5 Best Practices; Stop Repeating Prompts; addyosmani/agent-skills; Santosh Shinde; NVIDIA SkillEvaluator; Building Great Agent Skills: The Missing Manual (2026-06-29); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R18. Udowodnij zysk: próby parami z i bez skilla, ten sam model, ślepy sędzia lub zamrożone asercje, poziom szumu; zostaw tylko skille ponad szumem; powtórz po zmianie modelu.

- **Dlaczego:** Średni zysk jest mały; część skilli model już wchłonął; statyczne oceny słabo przewidują zysk. Przy nowym modelu skill potrafi hamować wynik (hobbling), więc zamiast usuwać wszystko na próbę lepiej porównać przebiegi z i bez skilla. DeepMind: wycofany skill zostawia ewaluację, która wykryje regres po zmianie modelu.
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 14
- **Stan w repo:** brak — .ai/okf/agent-hooks.md:22 mierzy tylko koszt tokenów skilli (309 → 807), nie zysk
- **Co poprawić:** Próby parami dla 5 skilli z evals; wyniki w evals/results.md z SHA skilla, modelem i kosztem.
- **Źródła:** Hype Kevin Uber; NVIDIA SkillEvaluator; Santosh Shinde; How to Build AI Agent Skills That Work; Part 12; RoboNuggets 10 NEW Rules; 4 Habits; 5 Best Practices; Are Agent Skills Overrated; Don't Build Agents, Build Skills Instead; 8 AI Coding Agent Skills (2026-11-24); Anthropic's Engineers Stopped Building AI Agents (2026-11-23); Everything You Know About Skills IS OUTDATED (2026-10-01); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R19. Binarne asercje zamrożone przed przebiegami; zestaw regresji; k=3 po każdej zmianie; sprawdzenie sąsiednich skilli.

- **Dlaczego:** Subiektywnych ocen nie da się liczyć; zmiany psują po cichu. Test w osobnej, świeżej sesji (nie w czacie, w którym skill budowano), przez subagenty bez kontekstu budowy; w pracy subiektywnej sprawdzaj funkcję (kolejność kroków, ładowanie referencji) albo użyj sędziego z opisem dobrego wyniku. DeepMind: ewaluacja przy każdej zmianie, zmiana tylko gdy poprawia wynik; 3–6 prób, izolowane środowisko; oceniaj wynik, nie ścieżkę.
- **Pewność:** high; **da się wymusić checkiem:** tak; **źródeł:** 10
- **Stan w repo:** częściowo — graders/*.md i expected_outcome w case.yaml (np. okf/evals/*); brak k i bramki
- **Co poprawić:** Uruchamiacz z k=3 dla zmienionego skilla.
- **Źródła:** Simon Scrapes; The Skill Engineering Playbook; Santosh Shinde; addyosmani/agent-skills; Stop Repeating Prompts; 5 Best Practices; How to Actually Build Claude Skills like a Pro (2026-07-18); Nate Herk Codex Skills (2026-09-19); Ben AI 8 New Rules (2026-10-06); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R20. Skille jak kod: Git, przegląd PR, właściciel, wersja zapisana w przebiegu, usuwanie nieaktualnych reguł.

- **Dlaczego:** Utrzymywalność i ślad zmian.
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 5
- **Stan w repo:** spełnione — CLAUDE.md: .claude/** to klasa C, merge tylko właściciel
- **Co poprawić:** Zapisywać SHA skilla w wynikach ewaluacji.
- **Źródła:** Stop Repeating Prompts; Writing Better Agent Skills; Don't Build Agents, Build Skills Instead; 9 Tips; Agent Skills Are Dependencies Now

## R21. Obce skille to zależności: przeczytaj wszystkie pliki, przypnij commit, prowadź manifest (źródło, commit, licencja, narzędzia, po co), skanuj, przeglądaj przy aktualizacji.

- **Dlaczego:** Audyt Snyk: ponad jedna trzecia skilli z problemem, kilkadziesiąt złośliwych (jeden zbiór danych).
- **Pewność:** high; **da się wymusić checkiem:** tak; **źródeł:** 12
- **Stan w repo:** częściowo — .claude/skills/NOTICE-superpowers.md:3 i .claude/skills/frontend-design/SOURCE.md:4 przypinają commity; brak manifestu i sprawdzenia
- **Co poprawić:** SOURCES.json albo metadata.source/commit/license; linter wymaga 40-znakowego SHA (S12).
- **Źródła:** IBM 5 Best Practices; 5 Best Practices; Shailesh Sharma; NVIDIA SkillSpector (2026-11-12); Agent Skills Are Dependencies Now; Your Agents Skills Are Dependencies; Build Once, Run on Any Agent; AI Agent Skills Explained Simply; Part 12; What Are Agent Skills? (2025-12-20); Building Great Agent Skills: The Missing Manual (2026-06-29); Anthropic's Engineers Stopped Building AI Agents (2026-11-23)

## R22. Skille z efektami ubocznymi tylko na wywołanie człowieka lub za bramką; minimalne allowed-tools; przegląd wstrzykiwania poleceń przez !.

- **Dlaczego:** allowed-tools z góry zatwierdza narzędzia i nie zależy od zaufania do workspace.
- **Pewność:** medium; **da się wymusić checkiem:** tak; **źródeł:** 6
- **Stan w repo:** częściowo — żaden skill nie ma allowed-tools ani !; writing-plans publikuje w Linear, kryterium commituje bez disable-model-invocation (zamierzone, niskie ryzyko)
- **Co poprawić:** Linter blokuje allowed-tools i ! poza listą dozwolonych (S10).
- **Źródła:** How to Build AI Agent Skills That Work; Matt Pocock workflow; Skills Never Fire; Part 12; Agent Skills Are Dependencies Now; Nate Herk

## R23. Poprawki do najmniejszego trwałego miejsca; mierz użycie; usuwaj nieużywane i wchłonięte skille, ale najpierw ustal, po co jest linia.

- **Dlaczego:** Skille starzeją się wraz z postępem modeli. Wspólne pliki zbierają osad (dopiski, których nikt nie śmie usunąć). Poprawki z rozmowy wracają do skilla tylko po potwierdzeniu człowieka (reguła samodoskonalenia, iteracja bez końca). /skill doctor pokazuje koszt i użycie każdego skilla (wg filmu z 2026-10-28, niezweryfikowane).
- **Pewność:** high; **da się wymusić checkiem:** nie; **źródeł:** 14
- **Stan w repo:** brak — nie znaleziono telemetrii użycia skilli ani procesu przycinania
- **Co poprawić:** Sprawdzić, czy /skill doctor działa w naszej wersji Claude Code i czy daje liczby użycia; jeśli nie, log użycia skilli hookiem. Kwartalny przegląd przycinania z testem usunięcia.
- **Źródła:** Nate Herk; 4 Habits; 9 Tips; Hype Kevin Uber; Lydia Hallie; RoboNuggets 6 NEW Rules; The Skill Engineering Playbook; Building Great Agent Skills: The Missing Manual (2026-06-29); How to Actually Build Claude Skills like a Pro (2026-07-18); Nate Herk Codex Skills (2026-09-19); Ben AI 8 New Rules (2026-10-06); Anthropic Just Shipped Claude 2.0 (2026-10-28); Anthropic's Engineers Stopped Building AI Agents (2026-11-23); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R24. Deklaruj wymagania i środowisko (binaria, system, sieć, kompatybilność).

- **Dlaczego:** Skill bez swojego narzędzia jest martwą kartką; nie zakładaj, że pakiet jest zainstalowany, tylko daj linię instalacji obok skryptu.
- **Pewność:** medium; **da się wymusić checkiem:** nie; **źródeł:** 6
- **Stan w repo:** częściowo — kryterium-test-najpierw/SKILL.md:35 wspomina laptop z Windows, a od 2026-11-28 laptop to WSL (.ai/okf/agent-hooks.md:17); binarium okf sprawdza stanowisko-check
- **Co poprawić:** Poprawić :35; dodać compatibility lub linię Wymaga tam, gdzie potrzebne narzędzie lub host.
- **Źródła:** RoboNuggets 10 NEW Rules; 4-Stage Code Health; Stop Repeating Prompts; What Are Agent Skills?; Part 12; Everything You Know About Skills IS OUTDATED (2026-10-01)

## R25. Tryb wywołania to jawna decyzja dla każdego skilla: model-invoked tylko wtedy, gdy skill ma się włączać sam; skille zawsze uruchamiane slashem dostają disable-model-invocation: true. Decyzję zapisać w przewodniku lub w skillu.

- **Dlaczego:** Opis każdego skilla model-invoked siedzi w kontekście każdego zapytania, a model i tak może pominąć pasujący skill, co wymusza testy wyzwalania (R17). User-invoked usuwa opis z kontekstu i niespodziewane wyzwolenia, ale obciąża pamięć użytkownika. To kompromis, nie reguła domyślna: Ben AI odradza auto-wywołanie, superpowers stawia na nie.
- **Pewność:** medium; **da się wymusić checkiem:** nie; **źródeł:** 6
- **Stan w repo:** brak — żaden SKILL.md w repo nie ma disable-model-invocation (grep: 0 trafień); wszystkie 8 skilli projektu jest model-invoked, decyzja nigdzie nie jest zapisana; najdłuższe opisy (kryterium-test-najpierw ~830 znaków) ładują się w każdej sesji
- **Co poprawić:** W przewodniku dodać pytanie: czy skill ma się włączać sam? Przejrzeć 8 skilli; dziś żaden nie jest wyraźnie tylko-slash, więc zmiana flag raczej nie jest potrzebna, ale skrócić opis kryterium-test-najpierw. Linter: disable-model-invocation na liście kluczy Claude Code (S11); ostrzeżenie, gdy suma opisów model-invoked rośnie ponad próg.
- **Źródła:** Building Great Agent Skills: The Missing Manual (2026-06-29); How to Actually Build Claude Skills like a Pro (2026-07-18); Ben AI 8 New Rules (2026-10-06); Skills Never Fire (2026-11-09); Anthropic Just Shipped Claude 2.0 (2026-10-28); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## R26. Testuj skill na każdym modelu i harnessie, który go uruchamia (u nas Sonnet, Opus, Codex przez AGENTS.md). Słabszy model pomija krok: doprecyzuj albo skryptuj. Nowszy model radzi sobie lepiej bez nakazu: usuń nakaz. Zostaw najtańszy model i wysiłek, który trzyma jakość.

- **Dlaczego:** To samo SKILL.md daje różne wyniki na różnych modelach; instrukcje pisane pod starsze modele hamują nowsze. Pojedynczy przebieg niewiele dowodzi (Nate Herk), więc test per model korzysta z tych samych prób co R18.
- **Pewność:** medium; **da się wymusić checkiem:** nie; **źródeł:** 6
- **Stan w repo:** brak — model-routing/SKILL.md przypisuje zadania do Sonnet i Opus; AGENTS.md:7 każe Codexowi czytać .claude/skills/<name>/SKILL.md; evals/*/case.yaml nie mają macierzy modeli i nie znaleziono uruchamiacza
- **Co poprawić:** Uruchamiacz ewaluacji z parametrem --model (sonnet, opus; codex dla skilli wskazanych w AGENTS.md); model zapisany w evals/results.md; powtórka przy zmianie domyślnego modelu.
- **Źródła:** RoboNuggets 10 NEW Rules (2026-10-05); Part 12 (2026-11-10); Everything You Know About Skills IS OUTDATED (2026-10-01); Nate Herk Codex Skills (2026-09-19); Anthropic's Engineers Stopped Building AI Agents (2026-11-23); Don't Ship Skills Without Evals (DeepMind, 2026-07-14)

## Okresy (jak zmieniały się zalecenia)

- **P1 Start i koncepcja** (2025-12 → 2026-01): Skill jako folder z SKILL.md, skryptami i zasobami; ładowanie stopniowe; skrypty jako narzędzia; MCP to łączność, skill to procedura. Anthropic sam nazwał otwarte problemy: ewaluacje, wyzwalanie, wersje. Hurtowe klonowanie zbiorów skilli było wtedy normą, później uznane za ryzyko.
- **P2 Praktyczny przepis** (2026-02 → 2026-05): Opis jako mechanizm wyzwalania (co, kiedy, frazy, negatywne wyzwalacze), taksonomia testów, sekcja gotchas, nie pisz oczywistości, pętle z binarnymi asercjami, telemetria użycia. Obalono tezę z grudnia o braku synchronizacji. Pojawił się spór: nakazowość kontra unikanie sterowania.
- **P3 Konsolidacja i praktyka twórców** (2026-06 → 2026-09): Missing Manual (2026-06-29) robi z trybu wywołania jawną decyzję: model-invoked kosztuje kontekst i bywa nieprzewidywalny, user-invoked obciąża użytkownika; przycinanie opiera na teście usunięcia (duplikacja, osad, no-opy). Twórcy (Ben AI, Nate Herk) ustalają ścieżkę budowy: zrób zadanie z modelem, popraw, dopiero potem zamień na skill; jednym promptem nie. Do tego lekko nachalne opisy, prawdziwa ekspertyza, uruchom skrypt zamiast go czytać, logika krytyczna w kodzie, jeden skill jedno zadanie, nagrywanie skilli z ekranu, schodzenie na tańsze modele, pierwsze liczby o łańcuchu dostaw. Zwrot: mocniejsze modele potrzebują mniej reguł, więcej osądu. Brakuje tylko wystąpienia DeepMind o ewaluacjach (2026-07-14).
- **P4 Skille jako artefakty inżynierskie** (2026-10 → 2026-11-12): Stopnie swobody (swoboda niska = skrypt), spis treści dla referencji ponad 100 linii, najważniejsze na początku, testy na każdym modelu z osobnym pytaniem dla Haiku, Sonnet i Opus oraz usuwanie nakazów, które szkodzą nowym modelom (Simon Scrapes 2026-10-01), listy z powrotem do kroku, linie instalacji obok skryptów, hooki zamiast wielkich liter, właściciel i wersja, instrukcja kontra egzekwowanie, przenośność frontmatter, semantyka allowed-tools, protokół testu wyzwalania, osobny czat do testu, /skill doctor do pomiaru kosztu skilli. Obalono styl emfatyczny i tezę, że więcej skilli zawsze pomaga. Sporne: dawny limit < 200 linii kontra 500 w specyfikacji.
- **P5 Dowody i przycinanie** (2026-11-14 → 2026-11-27): Próby parami z i bez skilla wobec szumu, zbiory wyzwalania z negatywami i podziałem na dostrajanie i sprawdzenie, k=3, małe lub zerowe średnie zyski, usuwanie skilli wchłoniętych przez model, okresowa ablacja przy nowym modelu (hobbling, 2026-11-23), bramki ukończenia, manifesty z przypiętymi commitami, przegląd obcego skilla przez agenta przed instalacją. Skille wykraczają poza procedury (bazy danych, definicje, systemy projektowe). Statyczna ocena jakości nie przewiduje realnego zysku.

## Luki

- Brak luk w źródłach: transkrypcję Don't Ship Skills Without Evals (2026-07-14, DeepMind) właściciel dostarczył 2026-11-29 (v2.1).
- Niezweryfikowane twierdzenia z nowych filmów: czytanie ok. 100 pierwszych linii referencji (head -100), /skill doctor z liczbami użycia, 90% skilli w sieci łamie układ, ponad 70 platform, cięcie promptu systemowego o 80%, jakość 95% kontra 75–80%; przypisania do przewodników Anthropic w filmach Bena AI i Simona Scrapesa.
- Brak decyzji o trybie wywołania skilli (R25) i testów per model (R26).
- Brak lintera skilli w scripts/checks/.
- Brak testów odsetka wyzwoleń i prób z i bez skilla; jedyny przypadek negatywny to writing-plans/evals/literowka-bez-planu.
- Nie znaleziono uruchamiacza dla istniejących folderów evals/; nie wiadomo, jak są dziś uruchamiane.
- Brak manifestu obcych skilli i skanowania.
- Brak telemetrii użycia skilli i procesu przycinania.
- model-routing ma dwie kopie (skill i docs/model-routing.md).
- kryterium-test-najpierw/SKILL.md:35 nieaktualne po przejściu laptopa na WSL.
- Kopia 10-wspolne.json w tej gałęzi nie ma claudeMd, a zainstalowany plik na laptopie ma (HOM-735); PR trzeba robić od świeżego main.
- Niezweryfikowane: ścieżka repo w CT 104, logowanie gh, właściciel repo w adresie gh api, limity harnessu z artykułów (1536 znaków, prompt-audit).
- Autorzy większości artykułów nieznani; daty trzech artykułów szacowane.
