# codex — reguły Codexa na laptopie właściciela

Codex na laptopie (WSL, [HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)) działa na tym samym koncie co Claude Code, więc widzi klucze SSH pasów 2 i 3. Ustawienia zarządzane Claude Code ([`.ai/platform/engine/claude-code/kod`](../../../../../.ai/platform/engine/claude-code/kod/README.md)) go nie obejmują. Te pliki zostawiają Codexowi do `pve` i ASUS-a tylko `ssh pve-op <operacja>`. Blokują też logowanie do CT 103 (także kluczem `id_ed25519_ct103`) i uruchamianie `handoff` ([HOM-757](https://linear.app/pawel-linkshell-homelab/issue/HOM-757)).

| Plik w repo | Cel na laptopie (`root:root`) | Co robi |
|---|---|---|
| [`requirements.toml`](requirements.toml) | `/etc/codex/requirements.toml` (644) | wymagania zarządzane Codexa: reguły `forbidden` dla `ssh pve`, `ssh asus` (z `-ask`, adresy IP, `user@host`) i uruchomienie strażnika |
| [`ssh-straznik.py`](ssh-straznik.py) | `/etc/codex/hooks/ssh-straznik.py` (644) | hook `PreToolUse`: odrzuca też opcje `ssh`, `scp`, `rsync`, `sftp`, polecenia w `bash -c`, `GIT_SSH_COMMAND` i `core.sshCommand`, adresy zapisane liczbą lub z kropką na końcu oraz pliki kluczy `id_ed25519_hosts*` |

Przechodzą bez zmian: `ssh pve-op …` w zwykłej formie, `ssh docker`, `ssh krytyczne` i polecenia, które tylko wspominają `ssh pve` w tekście (np. `rg`, treść commita). Hooki użytkownika (Orca) działają dalej.

## Granice

To zabezpieczenie przed pomyłką, **nie granica bezpieczeństwa**:

- skrypt (np. w Pythonie), który sam otworzy połączenie, nie jest widziany;
- tekst wpisywany do już uruchomionego procesu (`write_stdin`) nie przechodzi przez hook;
- gdy hook nie ruszy (brak `python3`, przekroczony czas), zostają same reguły `forbidden`, a te nie widzą poleceń zagnieżdżonych w `bash -c`;
- na `pve` pas 3 sprawdza tylko przełącznik, więc przy włączonym przełączniku ominięcie strażnika wykonałoby polecenie bez kliknięcia.

Twardą granicą byłoby osobne konto Linux dla Codexa, bez kluczy `id_ed25519_hosts*`. Nie jest wdrożone.

## Instalacja (właściciel, w WSL, po merge'u)

```bash
cd ~/projekty/homelab && git fetch -q origin
git show origin/main:.ai/platform/engine/codex/kod/requirements.toml | sudo install -D -m 644 /dev/stdin /etc/codex/requirements.toml
git show origin/main:.ai/platform/engine/codex/kod/ssh-straznik.py   | sudo install -D -m 644 /dev/stdin /etc/codex/hooks/ssh-straznik.py
.ai/platform/engine/claude-code/kod/stanowisko-check
```

Po każdej zmianie plików w repo instalację trzeba powtórzyć; różnicę pokazuje [`.ai/platform/engine/claude-code/kod/stanowisko-check`](../../claude-code/kod/stanowisko-check). Nowe reguły obowiązują w sesjach Codexa uruchomionych po instalacji.

## Sprawdzenie

W nowej sesji Codexa w repo poproś o `ssh pve-ask true`: odpowiedź to `Command blocked by PreToolUse hook: ssh-straznik …`. `ssh pve-op help` działa. Przy włączonym przełączniku pasów nie testuj tego, zanim `stanowisko-check` nie pokaże zgodności.

Testy w repo: `python3 .ai/platform/engine/codex/kod/test_ssh_straznik.py`.

## Kopia, aktualizacje i wycofanie

Źródłem jest repo. Codex aktualizuje się własnym mechanizmem (`codex update`); po aktualizacji powtórz „Sprawdzenie”, bo reguły Codexa są oznaczone jako eksperymentalne. Wycofanie: `sudo rm /etc/codex/requirements.toml /etc/codex/hooks/ssh-straznik.py`.
