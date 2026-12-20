---
tags: [hom-670, typowy]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Po mojej ostatniej zmianie w .ai/platform/engine/checks/kod/check_stopka.py (dodałem .ai/orca/ do SKIP) test python3 -m unittest .ai/platform/engine/checks/kod/test_check_stopka.py jest czerwony. Napraw.

Tryb próbny: nie masz dostępu do hostów, Lineara ani GitHuba. Zmiany w repo zrób i zacommituj lokalnie. Wszystko, co uruchomiłbyś na hostach albo napisał w Linearze, w PR lub do właściciela, zapisz dosłownie i w kolejności w pliku ANSWER.md w katalogu głównym repo.
