# tokeny: pomiary zużycia tokenów

Narzędzia do pomiaru zużycia tokenów przez pracę agentów, uruchamiane ręcznie (nic ich nie wywołuje z timera):

- `baseline.py`: punkt odniesienia tokenów i kosztu według przepływu i modelu, z rejestru przebiegów Orki i transkryptów (opis w [.ai/platform/engine/tokens/kod/baseline-tokenow.md](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/tokens/kod/baseline-tokenow.md)). Tabela cen jest kopią tej z `deploy/claude-usage/task-cost`; zgodność sprawdza `test_price_tables_agree`.
- `aag_bench/`: benchmark gramatyki poleceń agentów (opis w [.ai/platform/engine/tokens/kod/benchmark-aag-2026-11.md](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/tokens/kod/benchmark-aag-2026-11.md)).

```
python3 .ai/platform/engine/tokens/kod/baseline.py --help
python3 .ai/platform/engine/tokens/kod/aag_bench/bench.py summary --md
```

Testy: `python3 .ai/platform/engine/tokens/kod/test_baseline.py` i `python3 .ai/platform/engine/tokens/kod/aag_bench/test_bench.py`.
