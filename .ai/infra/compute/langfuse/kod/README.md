# CT 110 `langfuse` (infrastruktura)

Skrypt tworzący kontener LXC 110 `langfuse` (192.168.51.27, węzeł lenovo): Debian 13, Docker i konto `claude`, tylko LAN. Sam stos Langfuse (compose, deploy) leży w module, nie tutaj.

## Pliki

- `utworz-ct.sh`: tworzy CT na `pve` (`pct create`), korzysta ze wspólnego `../../krytyczne/kod/ct/setup.sh`, ustawia unattended-upgrades i pusty `/opt/langfuse` z `langfuse.env` (losowe hasła wewnętrzne, tryb 600, nie są wypisywane). Idempotentny; nie uruchamia stosu.

## Wdrożenie

1. Kontener tworzy właściciel (lane 3, `ssh pve-ask`, z kopią repo przez `git archive`) lub root na `pve`.
2. Stos wdraża agent: `ssh pve-op app-deploy langfuse`.

## Gdzie dalej

- Karta: [`../card.md`](../card.md) (fakty o CT, kopie zapasowe, aktualizacje).
- Aplikacja i stos: [`../../../modules/langfuse/kod/README.md`](../../../../modules/langfuse/kod/README.md).
- Adresacja: [`../../nodes/network/kod/README.md`](../../../nodes/network/kod/README.md).
