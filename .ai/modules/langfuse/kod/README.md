# Langfuse (CT 110)

Ślady pracy agentów LLM ([HOM-519](https://linear.app/pawel-linkshell-homelab/issue/HOM-519)). Jak korzystać: [docs/langfuse.md](../../../../docs/langfuse.md).

| Plik | Rola |
|---|---|
| `docker-compose.yml` | Langfuse v4 (web, worker), ClickHouse, Postgres, Redis, MinIO; wdraża `ssh pve-op app-deploy langfuse` |
| `utworz-ct.sh` | tworzy CT 110 na pve (root): Docker, konto `claude`, `unattended-upgrades`, `/opt/langfuse/langfuse.env` |
| `langfuse.env.example` | lista zmiennych `langfuse.env`, bez wartości |
| `beszel-agent.env.example` | `KEY=` klucz publiczny huba Beszela; plik `/opt/langfuse/beszel-agent.env` (600) tworzy właściciel **przed** `app-deploy langfuse` (bez `KEY` agent restartuje w pętli i wdrożenie się cofa; [HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562)) |

Wystawione są tylko port `192.168.51.27:3000` (WWW i API) i `192.168.51.27:45876` (agent Beszela `beszel-agent`, przyjmuje wyłącznie klucz huba; Docker przez `beszel-proxy`, tylko odczyt). Bazy i MinIO są dostępne wyłącznie w sieci stosu. Telemetria Langfuse jest wyłączona, a rejestracja kont zablokowana (`AUTH_DISABLE_SIGNUP`).

## Instalacja

1. **Właściciel, rezerwacja w routerze:** `langfuse` → `BC:24:11:6C:10:27` → `192.168.51.27`.
2. **Agent przez `ssh pve-ask`, za zgodą właściciela** (pliki z `origin/main`, jak CT 109):
   ```bash
   cd ~/homelab && git fetch -q origin && git archive origin/main .ai/infra/compute/langfuse/kod .ai/infra/compute/krytyczne/kod .ai/infra/updates/unattended-upgrades/kod | ssh pve-ask 'set -e; rm -rf /tmp/hom519; mkdir /tmp/hom519; tar -C /tmp/hom519 -xf -; sudo bash /tmp/hom519/.ai/infra/compute/langfuse/kod/utworz-ct.sh; rm -rf /tmp/hom519; sudo pct exec 110 -- grep -E "^LANGFUSE_INIT_PROJECT_(PUBLIC|SECRET)_KEY=" /opt/langfuse/langfuse.env | sed "s/^LANGFUSE_INIT_PROJECT_/LANGFUSE_/" | sudo pct exec 103 -- su claude -c "umask 077; mkdir -p ~/.config/homelab; cat > ~/.config/homelab/langfuse-ct103"; sudo pct exec 103 -- test -s /home/claude/.config/homelab/langfuse-ct103 && echo klucz-ct103-ok # HOM-519'
   ```
   Skrypt jest idempotentny. Na końcu wypisuje stan CT i klucz hosta (sekretów nie wypisuje). Ostatnia część wywołania przepisuje klucze projektu z `langfuse.env` do CT 103 bez pokazywania ich na ekranie.
3. **Agent:** `ssh pve-op self-update` (CT 110 w pve-op), potem `ssh pve-op app-deploy langfuse` i sprawdzenie `curl -s http://192.168.51.27:3000/api/public/health`.
4. **Klucz CT 103 bez agenta** (właściciel jako root na pve, gdy krok 2 robił sam): ta sama część co na końcu kroku 2, bez `sudo`:
   ```bash
   pct exec 110 -- grep -E '^LANGFUSE_INIT_PROJECT_(PUBLIC|SECRET)_KEY=' /opt/langfuse/langfuse.env \
     | sed 's/^LANGFUSE_INIT_PROJECT_/LANGFUSE_/' \
     | pct exec 103 -- su claude -c 'umask 077; mkdir -p ~/.config/homelab; cat > ~/.config/homelab/langfuse-ct103'
   ```
5. **Agent:** `ssh pve-op deploy claude-usage` (timer `ct103-langfuse`), potem `scripts/agent/langfuse-import` i sprawdzenie śladu w UI.
6. **Właściciel, logowanie:** e-mail `wlasciciel@homelab.local`, hasło odczytaj na pve: `pct exec 110 -- grep LANGFUSE_INIT_USER_PASSWORD /opt/langfuse/langfuse.env`. Zapisz je w Vaultwardenie. Zmiana hasła w UI wymaga kodu wysłanego mailem, a Langfuse nie ma skonfigurowanej poczty (adres `homelab.local` nie istnieje), więc zostaje wygenerowane hasło (24 znaki szesnastkowe z `openssl rand`, [HOM-552](https://linear.app/pawel-linkshell-homelab/issue/HOM-552)).

## Pamięć

`langfuse-web` ma limit 1 GiB i stertę Node.js 768 MB (`NODE_OPTIONS`). Przy limicie 768 MB sterta kończyła się już przy starcie i kontener restartował się w pętli.

## Dysk i logi ClickHouse

Dysk CT 110 (32 GB) zapełniały logi samego ClickHouse, nie ślady ([HOM-1006](https://linear.app/pawel-linkshell-homelab/issue/HOM-1006), pomiar 2026-12-05: ok. 3,2 GB tabel `system.*_log` i 1,1 GB plików logu, a ślady to ok. 90 MB w ClickHouse i 233 MB w MinIO). `clickhouse/system-logs.xml`:

- wyłącza `trace_log`, `metric_log`, `asynchronous_metric_log`, `opentelemetry_span_log` i `processors_profile_log` (Langfuse ich nie czyta);
- trzyma 7 dni `query_log`, `part_log`, `error_log`, `text_log` (od poziomu `warning`), `query_views_log`, `query_metric_log`, `background_schedule_pool_log` oraz zapisywane tylko przy rzadkich zdarzeniach `backup_log`, `crash_log`, `delta_lake_metadata_log`, `iceberg_metadata_log`, `query_thread_log` i `s3queue_log` ([HOM-1070](https://linear.app/pawel-linkshell-homelab/issue/HOM-1070)); `query_log` nie krócej niż 5 dni, bo worker Langfuse czyta z niego 3 dni;
- ogranicza pliki logu serwera do poziomu `warning` i rotacji 100 MB × 3.

Po zmianie TTL ClickHouse nie czyści starej tabeli, tylko zmienia jej nazwę na `<tabela>_<n>` i zakłada nową. To samo może się stać po aktualizacji ClickHouse. Wyłączone tabele zostają na dysku. Miejsce zwalnia dopiero `DROP TABLE` (w powłoce pve, root; kasuje tylko logi ClickHouse):

```bash
pct exec 110 -- docker exec langfuse-clickhouse bash -c '
set -e
q() { clickhouse-client --user clickhouse --password "$CLICKHOUSE_PASSWORD" -q "$1"; }
q "SYSTEM FLUSH LOGS"
for t in $(q "SELECT name FROM system.tables WHERE database = '\''system'\'' AND (match(name, '\''_log_[0-9]+$'\'') OR name IN ('\''trace_log'\'', '\''metric_log'\'', '\''asynchronous_metric_log'\'', '\''opentelemetry_span_log'\'', '\''processors_profile_log'\''))"); do
  echo "DROP system.$t"; q "DROP TABLE system.\`$t\` SYNC"
done'
```

Śladów Langfuse (baza `default`) i plików w MinIO nic nie usuwa: retencja danych jest tylko w wersji Enterprise, a reguła wygasania prefiksu `events/` w MinIO nie jest ustawiona (233 MB). Alarm Gatus „CT 110 dysk” od 70 %.

## Kopia i odtworzenie

Wszystko (wolumeny Dockera i `langfuse.env`) jest na dysku CT 110, więc obejmuje go nocny `vzdump` (`all=1`). Odtworzenie to przywrócenie CT 110 z PBS. Utrata danych oznacza tylko utratę historii śladów, bo transkrypcje źródłowe zostają w CT 103.
