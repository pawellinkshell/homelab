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
# modelUsage key of each raw token kind; the CLI does not split cache writes into 5m/1h there
KINDS = {"input_tokens": "inputTokens", "cache_creation_input_tokens": "cacheCreationInputTokens",
         "cache_read_input_tokens": "cacheReadInputTokens", "output_tokens": "outputTokens"}


def known_cost(value):
    """The cost in USD, or None: a missing or malformed cost is unknown, never 0 (HOM-2010)."""
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def tokens_by_model(model, usage, model_usage):
    """{model: {kind: raw tokens}} of every model of the call; without modelUsage the main model."""
    if isinstance(model_usage, dict) and model_usage:
        return {m: {k: int(v.get(key) or 0) for k, key in KINDS.items()}
                for m, v in model_usage.items() if isinstance(v, dict) and v} or tokens_by_model(model, usage, None)
    return {model or "": {k: int(usage.get(k) or 0) for k in KINDS}}


def zapisz_uzycie(katalog, usluga, res, model=None):
    """Append one JSONL line (ts, service, model, tokens, tokens_by_model, total_cost_usd) of a
    finished Claude Code call (`res` = its JSON result) to <katalog>/claude-koszty.jsonl. The model
    from res["modelUsage"] wins over `model`. tokens = input + cache writes + output.
    total_cost_usd is null when Claude Code gave no cost: no price is applied here.
    Never raises: a full disk must not fail the call."""
    try:
        u = res.get("usage") if isinstance(res.get("usage"), dict) else {}
        mu = res.get("modelUsage")
        if isinstance(mu, dict) and mu:
            model = next(iter(mu))
        linia = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 "service": usluga, "model": model or "",
                 "tokens": sum(int(u.get(k) or 0) for k in TOKENY),
                 "tokens_by_model": tokens_by_model(model, u, mu),
                 "total_cost_usd": known_cost(res.get("total_cost_usd"))}
        with open(os.path.join(katalog, PLIK), "a", encoding="utf-8") as f:
            f.write(json.dumps(linia, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 - logging only
        pass
