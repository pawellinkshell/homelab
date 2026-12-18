# Wiedza agentów (HOM-453)

Strona z kartami wiedzy agentów (OKF, `.ai/okf/` i karty modułów i usług platformy, `.ai/modules/*/card.md` i `.ai/platform/services/*/agent/card.md`). Pokazuje graf połączeń między kartami, czytnik karty, filtry według domen i listę kart przeterminowanych.

| Gdzie | Adres |
|---|---|
| Dla ludzi | `https://lab.home:8175` (jedno logowanie Pocket ID, grupa `admin`) |
| W LAN (Caddy w CT 107, bramka, Gatus) | `http://192.168.51.12:8175` |
| Stan budowania | `http://192.168.51.12:8175/zdrowie` → `ok <sha> <czas> karty=N` |
| Dla agentów (bramka) | `http://192.168.51.25:8200/zdrowie/wiedza`, cała strona: `/zdrowie/wiedza-strona` |

## Jak to działa

1. **Budowanie w CT 103:** `wiedza-budowa` (komponent `claude-usage`, timer o :07 i :37) pobiera `origin/main`. Wypakowuje `.ai/` i skrypty przez `git archive`, bez katalogu roboczego. Potem buduje stronę skryptem `.ai/modules/wiedza/kod/budowa/zbuduj.py` i kopiuje `index.html` oraz `zdrowie` przez `ssh docker` do `/opt/wiedza/strona`. Działa tylko wtedy, gdy `main` się zmienił.
2. **Serwer w CT 101:** ten stos, czyli sam nginx bez roota i tylko do odczytu, z limitem 32 MB. Przyjmuje tylko GET i HEAD. Strona nie ładuje niczego z internetu: dane i skrypt są w `index.html`.

Repozytorium jest prywatne, więc stronę buduje CT 103, który ma już klon repo. CT 101 tylko ją serwuje.

## Pierwsza instalacja (agent, po scaleniu PR)

```bash
ssh pve-op self-update                 # polityka pve-op z nowym stosem „wiedza”
ssh pve-op deploy claude-usage         # wiedza-budowa + timer w CT 103
ssh pve-op mkdir-app 101 wiedza        # /opt/wiedza (właściciel claude)
/usr/local/bin/wiedza-budowa --force   # pierwsza strona; tworzy /opt/wiedza/strona
ssh pve-op deploy bramka               # /zdrowie/wiedza dla smoke i przeglądarki agentów
ssh pve-op deploy smoke
python3 .ai/platform/services/smoke/kod/wdroz.py wiedza  # wdrożenie stosu + smoke, przy błędzie wycofanie
ssh pve-op deploy lab                  # https://lab.home:8175
python3 .ai/platform/services/smoke/kod/wdroz.py homepage  # kafelek „Wiedza agentów” i wpis w Gatusie (CT 109)
```

Kolejność ma znaczenie:

- `strona/` musi powstać przed `app-deploy`. Inaczej Docker założy ją jako root i kopiowanie z CT 103 się nie uda.
- Bramka i smoke muszą być wdrożone przed `wdroz.py wiedza`. Smoke sprawdza stronę przez bramkę; bez trasy `/zdrowie/wiedza` dostaje 404 i wycofuje wdrożenie.

## Kopia zapasowa i aktualizacje

- Kopia: nie jest potrzebna. `strona/` odtwarza się przy następnym budowaniu (`wiedza-budowa --force`).
- Obraz nginx: Renovate łączy poprawki sam, a `homelab-renowacja` wdraża je i sprawdza smoke. WUD pokazuje nowe wersje.
- System CT 101 i CT 103: `unattended-upgrades`, jak wszędzie.

## Testy

```bash
python3 .ai/modules/wiedza/kod/budowa/test_zbuduj.py
```
