# Zapora dla agentów: CT 103 i CT 104 tylko przez bramkę (HOM-247)

Agenci AI (CT 103 `claude`, CT 104 `orca`) czytają aplikacje przez [bramkę podglądu](../../bramka/kod/README.md#bramka-podglądu-dla-agentów). Bez zapory mogą ją ominąć, bo porty aplikacji w LAN są otwarte (Immich `:2283`, Paperless `:8000`, PVE `:8006`, Home Assistant). Te pliki to reguły zapory Proxmoxa dla ruchu **wychodzącego** z obu kontenerów do LAN. Internet zostaje otwarty (Claude, GitHub, Linear, OpenRouter), ruch przychodzący też.

Zadanie: [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247). Zaporę włączył właściciel na `pve`. Zmianę `103.fw` zatwierdza właściciel scaleniem PR (klasa C), a instaluje ją `pve-op` ([HOM-2248](https://linear.app/pawel-linkshell-homelab/issue/HOM-2248)); `104.fw`, `cluster.fw` i `host.fw` wgrywa tylko właściciel, bo błąd w nich odciąłby też CT 104, z której cofa się zmianę.

## Pliki

| Plik | Na `pve` | Co robi |
|---|---|---|
| [`cluster.fw`](cluster.fw) | `/etc/pve/firewall/cluster.fw` | włącza zaporę PVE; ruch do hosta bez filtrowania (`policy_in: ACCEPT`) |
| [`host.fw`](host.fw) | `/etc/pve/nodes/pve/host.fw` | zapora samego hosta `pve` wyłączona: filtrowane są tylko CT 103 i CT 104 |
| [`103.fw`](103.fw) | `/etc/pve/firewall/103.fw` | reguły CT 103 |
| [`104.fw`](104.fw) | `/etc/pve/firewall/104.fw` | reguły CT 104 |

Filtrowane są tylko karty sieciowe z `firewall=1`. Ustawiamy je tylko w CT 103 i CT 104, więc inne maszyny (CT 101, VM 100, CT 105) działają jak dotąd.

## Co jest dozwolone w LAN

Wszystko, czego nie ma w tabeli, kończy się odmową (`REJECT`: od razu „połączenie odrzucone”, bez czekania). Odmowy trafiają do `/var/log/pve-firewall.log`.

| Cel | CT 103 | CT 104 | Po co |
|---|---|---|---|
| AdGuard `192.168.51.13:53`, router `192.168.51.1:53` | ✅ | ✅ | DNS |
| Bramka `192.168.51.25:8200–8205` (CT 108) | ✅ | ✅ | jedyna droga do Immicha, Paperlessa, API PVE i HA oraz przeglądarki agentów (`8205`); `8200` to testy zdrowia wszystkich aplikacji |
| Bramka `192.168.51.25:8207–8218` (CT 108) | ✅ | ✅ | panel Homepage i strony startowe aplikacji przez bramkę ([HOM-554](https://linear.app/pawel-linkshell-homelab/issue/HOM-554), [HOM-620](https://linear.app/pawel-linkshell-homelab/issue/HOM-620)); smoke w CT 103 używa m.in. `8208`, `8209`, `8212`, `8215` |
| Bramka `192.168.51.25:8206` (CT 108) | ✅ | ❌ | zmiany konfiguracji Home Assistant przez listę dozwolonych operacji, tylko sesje Claude'a w CT 103 ([HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354)); bramka i tak wpuszcza tu tylko CT 103 |
| `pve` `192.168.51.10:22` | ✅ | ✅ | `ssh pve-op` (oba), pasy 2 i 3 `ssh pve` / `pve-ask` (CT 103) |
| CT 109 `192.168.51.26:22` | ✅ | ✅ | CT 103: `ssh krytyczne` (smoke `wud-krytyczne`, sejf); CT 104: tunel `sejf-tunel` do sejfu agentów ([sejf](../../../services/vaultwarden/kod/README.md#sejf-agenci)). Porty aplikacji CT 109 (Homepage, `hoststats`, Gatus, Beszel) zostają zamknięte |
| ping (ICMP) w LAN | ✅ | ✅ | diagnostyka |
| **Wyjątek:** Paperless MCP `192.168.51.12:8130` | ✅ | ✅ | agenci szukają dokumentów przez MCP; MCP ma własny token na każdy CT i sam działa tylko do odczytu, więc bramka nic by nie dodała |
| **Wyjątek:** `ssh docker` `192.168.51.12:22` | ✅ | ❌ | wdrożenia i zrzuty panelu z CT 103. Uwaga: grupa `docker` w CT 101 to pełny dostęp do CT 101, więc ta droga omija zaporę; od HOM-309 bramka i jej dane logowania są w osobnym CT 108, poza tą drogą |
| **Wyjątek:** Firefly `192.168.51.12:8100` | ✅ | ❌ | skrypty finansowe (`.ai/modules/firefly/kod/finanse`) z Twoim tokenem podanym przez `read -rs`. Bramka nie może dać Firefly tylko do odczytu (tokeny Firefly mają pełny dostęp), a agent bez tokenu widzi tylko stronę logowania |
| **Wyjątek:** asystent głosowy `192.168.51.12:10200` i `:10300` | ✅ | ❌ | test `smoke glos` pyta Piper i Speech-to-Phrase o opis (Wyoming `describe`). Protokół Wyoming nie ma haseł ani HTTP, więc bramka go nie przeniesie; usługi tylko zamieniają tekst na mowę i mowę na tekst, a przez Wyoming nie da się dostać do HA ([stos](../../../../modules/glos/kod/README.md)) |
| **Wyjątek:** Whisper `192.168.51.12:10301` | ✅ | ❌ | test `smoke pytania` pyta Whisper o opis (Wyoming `describe`); jak Piper: tylko mowa na tekst, bez drogi do HA. Port pytań do Claude'a `:11434` zostaje zamknięty: smoke czyta listę modeli przez bramkę (`/zdrowie/pytania`), więc agent nie zużyje dziennego limitu ([stos](../../../../modules/pytania/kod/README.md)) |
| **Wyjątek:** Paperless `192.168.51.12:8000` i Immich `192.168.51.12:2283` | ✅ | ❌ | test logowania w smoke (stos `logowanie`): konto `agent-e2e` bez danych właściciela loguje się i czyta tylko własną stronę konta, Immich od razu się wylogowuje ([HOM-642](https://linear.app/pawel-linkshell-homelab/issue/HOM-642), zgoda właściciela z 21.12). Odczyt danych dalej tylko przez bramkę (`8201`, `8202`); inne porty aplikacji zostają zamknięte |
| ASUS `192.168.51.14:22` | ✅ | ❌ | pasy 2 i 3 na ASUS-ie (`ssh asus`, `asus-ask`) |
| Orca `192.168.51.16:80` | ✅ | — | rejestr przebiegów Orca (`orca-rejestr`) z CT 103 |
| CT 104 `192.168.51.16:22` | ✅ | — | `langfuse-zrodla` czyta nowe linie transkrypcji Claude'a i decyzji bramki Jev z CT 104 i wysyła je do Langfuse. Używa osobnego klucza z `command=` i `restrict`, który pozwala tylko na odczyt. CT 104 nie dostaje klucza Langfuse ani nowego wyjścia ([HOM-1433](https://linear.app/pawel-linkshell-homelab/issue/HOM-1433)) |
| Langfuse `192.168.51.27:3000` | ✅ | ❌ | `langfuse-import` wysyła ślady sesji, `langfuse-zrodla` przebiegi Orca (z rejestru Orca) i wywołania `claude -p` z CT 101 (przez `ssh docker`), test `smoke langfuse` ([HOM-519](https://linear.app/pawel-linkshell-homelab/issue/HOM-519), [HOM-520](https://linear.app/pawel-linkshell-homelab/issue/HOM-520)); CT 104 nic nie wysyła, więc bez reguły w `104.fw` |
| CT 103 `192.168.51.15:8770` | — | ✅ | koszty zadań dla cotygodniowej oceny agentów (`agent-eval`, `grade.py`) |

**Ruch przychodzący do CT 104** nie jest filtrowany (`policy_in: ACCEPT`), więc Orca na laptopie łączy się ze swoim serwerem w CT 104 przez SSH (`dev@orca.home`, [HOM-660](https://linear.app/pawel-linkshell-homelab/issue/HOM-660)). Serwer Orca (`orcad`) słucha tylko na `127.0.0.1`, a laptop dostaje adres z puli DHCP, więc reguła na adres źródłowy nie miałaby sensu. Kroki agentów Orca wychodzą z CT 104 drzwiami z tabeli wyżej; kroki Codex dodatkowo nie mają sieci w swojej piaskownicy. `.ai/platform/services/smoke/kod/test_zapora.py` pilnuje, żeby `104.fw` nie dostał reguły `IN`.

Zablokowane między innymi: wszystkie inne porty CT 101 (w CT 104 też Immich i Paperless; Jellyfin, Navidrome, Spliit, File Browser, poczta), porty aplikacji CT 109 (Homepage z zapisanymi danymi logowania widżetów, panel „Dom”, `hoststats`, Gatus, Beszel), `pve:8006` (API i panel PVE), Home Assistant, panele AdGuarda i routera oraz urządzenia smart home: `inwentarz.py` w CT 103 łączy się dziś wprost z mostkiem Hue, Dirigerą i Roombami i po włączeniu zapory przestanie (tak jak HA: smart home tylko przez bramkę). Budzenie ASUS-a (WoL) nie idzie z CT 103, tylko przez `ssh pve-ask` (procedura okna w [aktualizacjach](../../../standards/updates/kod/README.md)). IPv6 w LAN też jest zablokowany (CT 104 ma adres ULA, ale DNS i połączenia idą po IPv4).

## Ograniczenia

- **`ssh docker` (CT 103)**: kto ma grupę `docker` w CT 101, ma w praktyce roota w CT 101 i stamtąd dociera do wszystkiego. Zapora zamyka drogę HTTP z CT 103, nie tę. Dane logowania bramki są od HOM-309 w CT 108 (`.env` roota), więc ta droga ich nie odsłania; reszta CT 101 tak.
- **Tailscale w CT 104**: węzeł `orca` jest w tailnecie. Ruch Tailscale to tunel, w który zapora PVE nie zagląda, a aplikacje w CT 101 mają w tailnecie własne węzły (Paperless `docs`, Firefly `finanse` i inne) oraz trasę do LAN. Tę drogę zamykają tylko reguły dostępu (ACL) w panelu Tailscale — osobne zadanie dla właściciela (link w HOM-247).

## Wymagania przed włączeniem

1. Bramka działa: `python3 .ai/platform/services/smoke/kod/smoke.py bramka` w CT 103 bez ❌.
2. Testy smoke w nowej wersji (przez bramkę) wdrożone: `ssh pve-op deploy smoke`.
3. Token bramki leży też w CT 104 (`~dev/.config/homelab/bramka-token`), inaczej `pve-diag` w CT 104 straci API PVE.
4. Po konserwacji hosta ([HOM-49](https://linear.app/pawel-linkshell-homelab/issue/HOM-49)), nie w trakcie.

## Włączenie (właściciel, na `pve` jako root)

Pliki pochodzą z lustra repo, które na `pve` trzyma `pve-op` (`/var/lib/pve-op/repo.git`, własność roota), z commitu podanego w prośbie (`S`). Nie z klonu w CT 103: tamten należy do agenta. Agent przed prośbą odświeża lustro (`ssh pve-op drift`). Wszystkie kroki w jednym bloku; każdy krok sprawdza poprzedni:

```bash
# 0. Commit z prośby agenta; musi być w lustrze i na main
S=<sha z prośby>
G=/var/lib/pve-op/repo.git
git --git-dir=$G merge-base --is-ancestor "$S" refs/remotes/origin/main && echo "commit OK"
g() { git --git-dir=$G show "$S:$1"; }
# zapisuje plik tylko, gdy git go oddał (zły commit nie zostawi pustych reguł)
put() { t=$(g "$1") && [ -n "$t" ] && printf '%s
' "$t" > "$2" || echo "STOP: $1"; }

# 1. Stan przed
pve-firewall status; ls /etc/pve/firewall/ /etc/pve/nodes/pve/host.fw 2>&1

# 2. Pliki reguł (bez efektu, dopóki karty nie mają firewall=1)
put .ai/platform/engine/zapora-agentow/kod/103.fw /etc/pve/firewall/103.fw
put .ai/platform/engine/zapora-agentow/kod/104.fw /etc/pve/firewall/104.fw
put .ai/platform/engine/zapora-agentow/kod/host.fw /etc/pve/nodes/pve/host.fw
put .ai/platform/engine/zapora-agentow/kod/cluster.fw /etc/pve/firewall/cluster.fw
sleep 15; pve-firewall status

# 3. Filtrowanie kart CT 103 i CT 104 (sieć kontenera mruga na kilka sekund;
#    przy CT 104 Orca na laptopie traci połączenie i sama je odnawia).
#    Działa też, gdy net0 ma już firewall=0 albo firewall=1.
for ct in 103 104; do
  pct set $ct --net0 "$(pct config $ct | sed -n 's/^net0: //p' | sed 's/,firewall=[01]//'),firewall=1"
  pct config $ct | grep '^net0:.*firewall=1' || echo "CT $ct: brak firewall=1"
done
# compile dopiero teraz: przed firewall=1 kart veth10[34]i0 nie ma w regułach
pve-firewall compile 2>&1 | grep -c 'veth10[34]i0'

# 4. Sprawdzenie (plan testów niżej); pve-firewall wczytuje reguły ok. 10 s
sleep 15
g .ai/platform/services/smoke/kod/zapora.py | pct exec 103 -- python3 -
g .ai/platform/services/smoke/kod/zapora.py | pct exec 104 -- python3 -
```

Oczekiwane: po kroku 2 `pve-firewall status` → `Status: enabled/running`; po kroku 3 (już po `firewall=1`) `compile` → liczba większa od zera; w kroku 4, po odczekaniu 15 s, obie tabele `zapora.py` bez ❌. `compile` przed `pct set` daje 0, a `zapora.py` uruchomiony od razu pokazuje ❌ (05.12.2026): to kolejność, nie błąd reguł.

## Plan testów

| # | Test | Gdzie | Oczekiwane |
|---|---|---|---|
| 1 | `python3 .ai/platform/services/smoke/kod/zapora.py` przed włączeniem | CT 103, CT 104 | porty z listy „zamknięte” są otwarte (❌): to droga obejścia bramki, która zniknie. Wynik z 05.12: CT 103 18 takich portów, CT 104 25 |
| 2 | to samo po włączeniu | CT 103, CT 104 | 0 ❌: drzwi z tabeli otwarte, reszta odrzucona |
| 3 | `curl -sS -m 5 http://192.168.51.12:8096/` (Jellyfin) | CT 103 | `Connection refused` |
| 4 | `curl -sS -m 5 -H "Authorization: Bearer $(cat ~/.config/homelab/bramka-token)" http://192.168.51.25:8201/api/server/ping` | CT 103 (użytkownik `claude`) | `{"res":"pong"}` |
| 5 | `python3 /usr/local/lib/homelab-smoke/smoke.py` | CT 103 (użytkownik `claude`) | 0 ❌ (kafelek „Testy działania” zielony po następnym przebiegu) |
| 6 | `ssh pve-op status 103`, `ssh docker true`, rejestr Orca z CT 103 | CT 103 | działają |
| 7 | `pve-diag node` | CT 104 (użytkownik `dev`) | stan węzła (przez bramkę `:8203`) |
| 8 | `curl -sS -m 5 https://api.github.com/zen` | CT 103, CT 104 | odpowiedź (internet otwarty) |
| 9 | `grep -E 'veth10[34]' /var/log/pve-firewall.log \| tail` po dobie | `pve` | tylko odmowy, których się spodziewamy; nieoczekiwane → nowy wyjątek w tym pliku i w tabeli |

Testy 3–8 agent wykonuje sam po włączeniu i wpisuje wynik do HOM-247.

## Wycofanie

Od razu, bez mrugnięcia sieci (zapora czyta zmiany w ok. 10 s):

```bash
sed -i 's/^enable: 1/enable: 0/' /etc/pve/firewall/103.fw /etc/pve/firewall/104.fw
```

Całkiem: dodatkowo `sed -i 's/^enable: 1/enable: 0/' /etc/pve/firewall/cluster.fw` i `pct set 10x --net0 …` bez `,firewall=1`.

## Zmiana reguł

`103.fw`: PR klasy C, po scaleniu przez właściciela agent **z CT 104** (ma osobne reguły, więc błąd w `103.fw` nie odbiera mu drogi powrotu):

```bash
ssh pve-op deploy-diff zapora-agentow
ssh pve-op deploy zapora-agentow
```

Po 15 s (`pve-firewall` sam czyta plik co ok. 10 s) w CT 103 `python3 .ai/platform/services/smoke/kod/zapora.py`. Każde ❌ albo brak połączenia z CT 103: od razu `ssh pve-op deploy-rollback zapora-agentow` z CT 104. `renowacja` nie wdraża tego sama, a `deploy` nie działa w oknie kopii 01:55–04:47.

`104.fw`, `cluster.fw`, `host.fw`: po scaleniu właściciel kopiuje plik jak w krokach 0 i 2 (wystarczy `S=…`, `G=…`, `g()`, `put()` i `put .ai/platform/engine/zapora-agentow/kod/104.fw /etc/pve/firewall/104.fw`).

 `.ai/platform/services/smoke/kod/test_zapora.py` pilnuje, żeby `zapora.py` i pliki reguł mówiły to samo.
