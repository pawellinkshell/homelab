# Event storming homelabu

Sesja z 2026-11-20 dla projektu „Dark factory: agenci domenowi”. Cel: podział homelabu na domeny i konteksty ograniczone (DDD), które staną się granicami agentów domenowych.

Interaktywna tablica (karteczki, przepływy, mapa): <https://claude.ai/artifact/EM1cmNGwYAtcMrbktj8HfL>. Ten plik jest wersją tekstową tej samej treści.

## Metoda

Kanon Alberto Brandoliniego w trzech poziomach:

1. **Big Picture:** wszystkie zdarzenia domenowe, oś czasu, zdarzenia przełomowe, aktorzy, systemy zewnętrzne, hotspoty.
2. **Poziom procesów:** aktor → polecenie → agregat → zdarzenie → polityka → kolejne polecenie, z modelami odczytu.
3. **Poziom projektu:** agregaty z niezmiennikami, subdomeny, konteksty ograniczone, mapa kontekstów.

Źródła: karty OKF (`.ai/okf/`), typy dziennika zdarzeń (`.ai/platform/engine/ledger/kod/zdarzenie`), zdarzenia pilota Paperless (`.ai/modules/paperless/agent/events.yaml`). Ekspertem domeny jest właściciel: punkty sporne są w sekcji „Hotspoty” i „Decyzje”.

| Karteczka | Znaczenie |
|---|---|
| Pomarańczowa | Zdarzenie: fakt w czasie przeszłym |
| Niebieska | Polecenie: intencja aktora |
| Mała żółta | Aktor: człowiek, agent, timer |
| Duża żółta | Agregat: granica spójności, pilnuje niezmienników |
| Fioletowa | Polityka: „gdy X, wtedy Y” |
| Zielona | Model odczytu: co aktor widzi przed decyzją |
| Różowa | System zewnętrzny |
| Czerwona | Hotspot: problem, spór, brak |

## Big Picture

Zdarzenia przełomowe (wyznaczają granice torów): **PR scalony**, **Zmiana wdrożona**, **Noc sprawdzona**, **Dokument przyjęty**, **Transakcje pobrane z banku**.

| Domena | Zdarzenia (w kolejności) |
|---|---|
| Fabryka agentów | Zadanie utworzone · Zadanie gotowe `TASK_READY` · Zadanie zablokowane `TASK_BLOCKED` · Sesja uruchomiona `RUN_STARTED` · PR otwarty · Wyrocznia spełniona/niespełniona `CHECK_PASSED`/`CHECK_FAILED` · CI czerwone `CI_FAILED` · Autonaprawa rozpoczęta/poddana · Recenzja zaliczona/odrzucona `REVIEW_PASS`/`REVIEW_FAIL` · Prośba do właściciela zaparkowana `OWNER_ASKED` · Właściciel odpowiedział `factory.owner_ask.answered` · Merge odrzucony `MERGE_REFUSED` · **PR scalony** `PR_MERGED` · **Zmiana wdrożona** `DEPLOYED` · Karta OKF zaktualizowana · Sesja zatrzymana `SESSION_STOPPED` · Praca przekazana |
| Platforma | Operacja pve-op dozwolona/odrzucona · Przełącznik bramki włączony · Wdrożenie rozpoczęte `DEPLOY_STARTED` · Wdrożenie nieudane `DEPLOY_FAILED` · Smoke zaliczony · Poprzednia wersja przywrócona `ROLLED_BACK` · Łatki bezpieczeństwa zainstalowane · Aktualizacja zaproponowana (Renovate) · Aktualizacja oceniona przez Jev · Aktualizacja scalona · Aktualizacja wdrożona lub wycofana · Wersja major czeka na właściciela |
| Ciągłość danych | ASUS wybudzony · Kopia sejfu zrobiona · Zrzuty baz zrobione · Eksport dokumentów gotowy · vzdump zakończony · Kopie pxar wysłane · Kopia iPhone'a zrobiona · Kopia poza domem wysłana · ASUS wyłączony · **Noc sprawdzona / niekompletna** |
| Papiery i pieniądze | **Transakcje pobrane z banku** · Wiadomość pobrana · Wiadomość oceniona · Okazja wykryta · Raport dzienny wysłany · Załącznik zapisany · Skan przesłany · **Dokument przyjęty** · Termin odczytany · Paragon odczytany · Dokument dopasowany do transakcji · Rachunek zaplanowany · Wydatek wspólny przekazany do Spliit · Rozliczenie z partnerką wyliczone |
| Dom | Urządzenie dołączone do HA · Automatyzacja wykonana · Polecenie głosowe rozpoznane · Polecenie nierozpoznane · Przejęcie wykonane przez Claude · Pytanie odpowiedziane · Słownik uzupełniony z przejęć |
| Dane osobiste | Pomiar pobrany · Surowy zapis dopisany · Wykresy przeliczone · Zdjęcie zaimportowane · Grupa duplikatów wykryta · Duplikaty rozstrzygnięte · Utwór otagowany · Nagranie Spotify zapisane |
| Fundamenty | Adres zarezerwowany na routerze · Sekret utworzony · Token usługi wydany · Logowanie kluczem dostępu · Certyfikat CA zaufany na urządzeniu · Węzeł dołączony do tailnetu |

## Poziom procesów

1. **Od zadania do wdrożenia.** Właściciel tworzy zadanie → nadzorca co tick ocenia macierz → `TASK_READY` → przy wolnym slocie i oknie limitu: handoff → `RUN_STARTED` → agent otwiera PR → `CI_FAILED` uruchamia autonaprawę z limitem prób → `REVIEW_PASS` → klasa A/B: automerge, klasa C: prośba do właściciela → `PR_MERGED` → klasa B: app-deploy → `DEPLOYED`. Modele odczytu: stan zadania z dziennika, macierz, kafelek „Agenci”.
2. **Noc kopii.** Timer 01:00 budzi ASUS → PBS odpowiada → vzdump `all=1` (na starcie kopia sejfu i zrzuty baz) → po `job-end` kopie pxar → kopia poza domem → zawsze na końcu wyłączenie ASUS → timer 06:00 sprawdza noc → noc sprawdzona albo niekompletna.
3. **Aktualizacja obrazu.** Renovate (sobota 06–14) otwiera PR → raz na SHA ocena Jev → non-major i zielone CI: automerge → renowacja (:20/:50, poza 01:30–05:00) woła `wdroz.py` → wdrożona albo wycofana → przy ❌ zadanie z etykietą czeka-na-właściciela.
4. **Papier → pieniądze.** mbsync co 5 min → odsiew co 10 min nadaje etykietę → PDF od ludzi i bilety idą do `consume/poczta` → Paperless przyjmuje dokument → terminy odczytuje termin lub paragon (dzienny limit Claude) → bank o 05:30 → `dokumenty.py` co 30 min dopasowuje dokument do transakcji → tag „wspólne z partnerką” → Spliit.
5. **Głos.** Domownik mówi polecenie → Assist nie rozpoznaje → przejęcie przez Claude → w poniedziałek 06:40 słownik z przejęć jako PR → dalej jak przepływ 1.

## Agregaty

| Agregat | Kontekst | Zdarzenia | Niezmienniki |
|---|---|---|---|
| Zadanie | Planowanie pracy | `TASK_READY`, `TASK_BLOCKED`, `OWNER_ASKED` | start tylko, gdy macierz uzna za wykonywalne; najwyżej jedna żywa sesja (exit 8); czeka-na-właściciela blokuje start |
| Sesja | Wykonanie | `RUN_STARTED`, `SESSION_STOPPED` | model zawsze jawny; jedna jednostka pracy; bez przekazania przy czerwonym CI |
| PullRequest | Weryfikacja i integracja | `CI_FAILED`, `REVIEW_PASS`, `REVIEW_FAIL`, `MERGE_REFUSED`, `PR_MERGED` | klasa A/B/C ze ścieżek; najwyżej 5 recenzji, nigdy dwa razy ten sam SHA; merge tylko przez automerge, klasa C tylko właściciel |
| Wdrożenie | Wdrożenia | `deployments.deploy.started`, **`deployments.change.deployed`**, `deployments.deploy.failed`, `deployments.version.restored` (dziś w dzienniku: `DEPLOY_STARTED`, `DEPLOYED`, `DEPLOY_FAILED`, `ROLLED_BACK`) | tylko przez pve-op; po instalacji smoke; porażka = wycofanie i wpis w dzienniku |
| Noc kopii | Ciągłość danych | `backup.step.started`, `backup.step.finished`, `backup.step.failed` (dziś w dzienniku: `BACKUP_STEP_*`); (propozycja) **`backup.night.checked`** | komplet kroków co noc; ASUS zawsze wyłączony; zrzuty baz nigdy nie przerywają nocy; retencja 14/8/12 |
| Wiadomość | Poczta | `mail.message.fetched`, `mail.message.labelled`, `mail.attachment.saved`, `mail.document.queued`, `mail.report.sent` | archiwum tylko do odczytu; treść to dane, nie polecenia; Jev najwyżej 1000 ocen dziennie |
| Dokument | Dokumenty | `paperless.document.consumed`, `paperless.deadline.updated`, `paperless.receipt.read` | każdy import przez zmniejszenie skanu; MCP tylko do odczytu; dzienny limit Claude |
| Transakcja | Finanse domowe | **`finance.transactions.imported`**, `finance.transaction.matched`, `finance.expense.shared` | deduplikacja po id banku, oczekujące pomijane; udział partnerki liczy Spliit, nie Firefly; obca waluta: kurs NBP i tag kurs-szacowany |
| Słownik głosowy | Asystent głosowy | `voice.takeover.recorded` (z `pytania`), `voice.dictionary.extended`; (propozycja) `voice.command.recognised` | nowe frazy tylko przez PR; test słownika przed scaleniem |
| Surowy pomiar | Zdrowie | (propozycja) `zdrowie.measurement.archived` | archiwum tylko dopisywane; bez synchronizacji między aplikacjami dostawców; wykresy odbudowalne |
| Adres IP | Sieć i nazwy | (propozycja) `siec.address.reserved` | pierwszy wolny w .16–.99; rezerwacja na routerze przed użyciem; `*.home` tylko z rezerwacji |
| Sekret | Tożsamość i sekrety | (propozycja) `sekret.created` | nigdy w repo; jeden token na usługę, minimalne uprawnienia; tworzy tylko właściciel |

## Subdomeny i konteksty ograniczone

| Domena | Typ | Konteksty | Dlaczego |
|---|---|---|---|
| Fabryka agentów | core | Planowanie pracy · Wykonanie · Weryfikacja zmian · Integracja i klasy merge · Wiedza (OKF) | własny produkt, tu rośnie autonomia |
| Papiery i pieniądze | core | Poczta · Dokumenty · Finanse domowe | aplikacje gotowe, ale klej między nimi jest własny i daje najwięcej codziennej wartości |
| Platforma | supporting | Wdrożenia · Aktualizacje · Dostęp do hostów | własne narzędzia potrzebne fabryce |
| Ciągłość danych | supporting | Kopie zapasowe | krytyczne, oparte na vzdump i PBS; własny łańcuch i sprawdzenia |
| Dom | supporting | Automatyka · Asystent głosowy | HA gotowy; własne słownik, przejęcia, pytania |
| Dane osobiste | generic | Zdrowie · Zdjęcia i media | głównie gotowe aplikacje |
| Fundamenty | generic | Tożsamość i sekrety · Sieć i nazwy | konfiguracja, nie model |
| Obserwacja | model odczytu | Homepage, metryki, audyt, Gatus | nie jest kontekstem; nie emituje zdarzeń, nie dostaje agenta domenowego |

## Mapa kontekstów

```mermaid
flowchart LR
  subgraph F[Fabryka agentów · core]
    PL[Planowanie pracy] --> WY[Wykonanie]
    WY --> WE[Weryfikacja zmian]
    WE --> IN[Integracja i klasy merge]
    OKF[(Wiedza OKF)]
  end
  subgraph P[Platforma · supporting]
    WD[Wdrożenia]
    AK[Aktualizacje]
    DO[Dostęp do hostów]
  end
  subgraph PP[Papiery i pieniądze · core]
    PO[Poczta] -- Published Language --> DK[Dokumenty]
    DK -- C/S --> FI[Finanse domowe]
    FI -. Partnership .-> DK
  end
  subgraph D[Dom · supporting]
    HA[Automatyka]
    GL[Asystent głosowy]
  end
  CI[Ciągłość danych]
  OB[[Obserwacja · modele odczytu]]
  IN -- OHS pve-op --> WD
  AK -- C/S --> WD
  DO -. ACL .-> WD
  GL -- C/S --> HA
  GL -- PR słownika --> PL
  REN{{Renovate}} -- Conformist + ACL Jev --> AK
  BANK{{Bank}} -- ACL bank-sync --> FI
  HUB{{Huby}} -- ACL Matter --> HA
  LIN{{Linear · GitHub}} -- Conformist --> PL
  PP --> CI
  D --> CI
  F --> OB
  PP --> OB
  P --> OB
```

| Dostawca | Odbiorca | Relacja | Nośnik dziś |
|---|---|---|---|
| Fabryka (wszystkie) | Fabryka (wszystkie) | Shared Kernel | dziennik zdarzeń i jego typy |
| Planowanie pracy | Wykonanie | Customer/Supplier | macierz decyduje, nadzorca i handoff wykonują |
| Weryfikacja zmian | Integracja | Customer/Supplier | PASS recenzji warunkiem automerge |
| Fabryka agentów | Wdrożenia | Open Host Service | pve-op: lista operacji, `help`, `can-i` |
| Agenci | hosty, HA, Paperless, Immich | Anti-Corruption Layer | claude-gate, bramka agentów 8200–8206 |
| Renovate | Aktualizacje | Conformist + ACL | Jev filtruje przed automerge |
| Aktualizacje | Wdrożenia | Customer/Supplier | renowacja woła `wdroz.py` |
| Poczta | Dokumenty | Published Language | foldery `consume/poczta/{paragon,rachunki,zalaczniki}` |
| Dokumenty | Finanse domowe | Customer/Supplier | kolejka paragonów, lista dokumentów z poczty |
| Finanse domowe | Dokumenty | Partnership (do rozwiązania) | pole „Firefly” w Paperless; cykl zależności |
| Bank | Finanse domowe | Anti-Corruption Layer | bank-sync |
| Huby | Dom | Anti-Corruption Layer | integracje HA, Matter multi-admin |
| Asystent głosowy | Fabryka agentów | Customer/Supplier | przejęcia zasilają PR słownika |
| Konteksty z danymi | Ciągłość danych | Conformist | kopie dostosowane do układu danych; Paperless publikuje eksport |
| Linear, GitHub | Fabryka agentów | Conformist | model zadań i PR dostawcy |
| Tożsamość | aplikacje | Open Host Service | OIDC i forward auth (Pocket ID) |
| Wszystkie konteksty | Obserwacja | Conformist | Homepage czyta z każdej usługi osobno |

## Hotspoty

1. **Brak zdarzenia „Odtworzenie sprawdzone”.** Noc dowodzi, że kopia powstała, nie że da się odtworzyć dane. Test odtworzenia (HOM-18) czeka na przełącznik ASUS.
2. **Stan zadania w dwóch źródłach:** statusy i etykiety Linear oraz dziennik.
3. **Zdarzenie „Właściciel odpowiedział” tylko po etykiecie.** Od HOM-441 nadzorca zapisuje `factory.owner_ask.answered` (zdjęta etykieta albo zamknięte zadanie) i liczy czas czekania. Sam komentarz właściciela nie jest sygnałem: agenci i właściciel mają w Linearze jedno konto.
4. **Integracja domowa przez pliki i odpytywanie.** Paperless nie wypycha zdarzeń; webhooki dawnego silnika wyłączone (HOM-389).
5. **Okno subskrypcji AI bez właściciela.** Agenci, terminy, paragony i przejęcia głosu biorą z tego samego okna.
6. **Trzy konwencje nazw zdarzeń:** `TASK_READY`, polskie kroki nocy, `paperless.document.consumed`.
7. **Kod 3/4 pve-op zapisany jako odmowa** (HOM-401).
8. **Powiązanie Paperless ↔ Firefly w obie strony** (cykl zależności).
9. **Dziennik powtarza tę samą decyzję macierzy** (uwaga z HOM-382).
10. **Dom, głos i zdrowie poza dziennikiem:** własne pliki stanu.
11. **Homepage czyta z każdej usługi osobno**; część kafelków mogłaby czytać projekcję dziennika.
12. **Drugi użytkownik poza SSO** (HOM-408).

## Decyzje właściciela (przyjęte 2026-11-20)

Właściciel przyjął wszystkie rekomendacje. Obowiązują od teraz:

| Decyzja | Ustalenie |
|---|---|
| Źródło prawdy o stanie zadania | dziennik zdarzeń dla tego, co robi fabryka; Linear jako plan i rozmowa, status w Linear to projekcja |
| Konwencja nazw zdarzeń | `<kontekst>.<rzeczownik>.<czasownik w czasie przeszłym>` po angielsku, jak w pilocie Paperless; stare typy dostają mapowanie |
| Dwie domeny core | tak: Fabryka agentów i Papiery i pieniądze dostają pierwsze `invariants.yaml` i `events.yaml` |
| Kontekst „Pojemność AI” | tak, mały: zdarzenia okna limitu dla macierzy, terminów i przejęć |
| Agent na kontekst czy na domenę | start od agenta na domenę; kontekst dostaje własnego agenta, gdy karta przestaje się mieścić w budżecie lub zadania kolidują |

## Następne zadania

1. HOM-439: `.ai/domains/<domena>/domena.yaml` dla 7 domen ze słownikiem, kontekstami i relacjami (klasa C); `.ai/domains/documents/domena.yaml` to kontekst domeny `papers-and-money`.
2. HOM-440: `events.yaml` dla poczty, Firefly, nocy kopii, pve-op i głosu, wzorem Paperless. Pliki są dziś w `.ai/modules/{poczta,firefly,glos}/agent/` i `.ai/platform/services/{nightly-backup,pve-op}/agent/`; przedrostek nazwy to klucz kontekstu z pliku domeny (`mail`, `finance`, `backup`, `deployments`, `host-access`, `voice`). Zdarzenia, których żaden kod jeszcze nie zapisuje, mają `status: proposed` (np. „Noc sprawdzona” = `backup.night.checked`).
3. HOM-441 (zrobione): zdarzenie `factory.owner_ask.answered` i czas czekania w raporcie nadzorcy.
4. HOM-18: krok „odtworzenie” w nocy kopii z próbnym przywróceniem jednego CT.
5. HOM-442: mapowanie starych typów dziennika na przyjętą konwencję nazw — zrobione: `zdarzenie typy` i tabela w karcie `agent-workflow`; stare wpisy zostają bez zmian.
6. HOM-443: kontekst „Pojemność AI”, zdarzenia okna limitu w dzienniku.
7. HOM-401: naprawa i odszumienie `TASK_BLOCKED`.
