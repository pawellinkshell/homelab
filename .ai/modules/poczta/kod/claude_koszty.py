"""Cost log of Claude Code calls (HOM-348, one definition since HOM-630).

zapisz_uzycie appends one JSONL line per finished `claude -p` call to
<katalog>/claude-koszty.jsonl; claude-usage in CT 103 sums them (tile „Claude: limity”) and
langfuse-zrodla turns each line into a trace.

Source of truth: .ai/modules/pytania/kod/claude_koszty.py. pve-op app-deploy copies only files inside a
stack directory, so .ai/modules/poczta/kod/claude_koszty.py and .ai/modules/paperless/kod/terminy/claude_koszty.py
are byte-identical copies, checked by the tests of each stack:
  cp .ai/modules/pytania/kod/claude_koszty.py .ai/modules/poczta/kod/claude_koszty.py
  cp .ai/modules/pytania/kod/claude_koszty.py .ai/modules/paperless/kod/terminy/claude_koszty.py
Stdlib only.
"""
import datetime
import json
import os

PLIK = "claude-koszty.jsonl"
TOKENY = ("input_tokens", "cache_creation_input_tokens", "output_tokens")


def zapisz_uzycie(katalog, usluga, res, model=None):
    """Append one JSONL line (ts, service, model, tokens, total_cost_usd) of a finished Claude
    Code call (`res` = its JSON result) to <katalog>/claude-koszty.jsonl. The model from
    res["modelUsage"] wins over `model`. tokens = input + cache writes + output. Never raises:
    a full disk must not fail the call."""
    try:
        u = res.get("usage") if isinstance(res.get("usage"), dict) else {}
        mu = res.get("modelUsage")
        if isinstance(mu, dict) and mu:
            model = next(iter(mu))
        linia = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 "service": usluga, "model": model or "",
                 "tokens": sum(int(u.get(k) or 0) for k in TOKENY),
                 "total_cost_usd": float(res.get("total_cost_usd") or 0)}
        with open(os.path.join(katalog, PLIK), "a", encoding="utf-8") as f:
            f.write(json.dumps(linia, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 - logging only
        pass
