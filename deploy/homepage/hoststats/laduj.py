"""Ładowanie hoststats w testach (HOM-448). Nie jest wdrażany (brak wpisu w manifest.json).

Moduły w dziedziny/ czytają zmienne środowiskowe przy imporcie, więc każdy test ładuje je od nowa.
"""
import importlib.util
import os
import sys
import types
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def hoststats(env=None):
    """Load hoststats.py and dziedziny/* anew with env set; return a namespace.

    The namespace has every top-level name of hoststats.py and of each dziedziny module, plus the
    modules themselves (h.hoststats, h.poczta, h.podsumowanie, ...). Calls and shared state dicts
    work through it; a mock must patch the module that looks the name up, for example
    mock.patch.object(h.podsumowanie, "render"), never the namespace.
    """
    for name in [n for n in sys.modules if n == "dziedziny" or n.startswith("dziedziny.")]:
        del sys.modules[name]
    with mock.patch.dict(os.environ, env or {}):
        spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
        assert spec and spec.loader
        main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(main)
    mods = {n.split(".", 1)[1]: m for n, m in sys.modules.items() if n.startswith("dziedziny.")}
    ns = types.SimpleNamespace()
    for m in [*mods.values(), main]:
        vars(ns).update({k: v for k, v in vars(m).items() if not k.startswith("__")})
    clash = {k for k in set(mods) & set(vars(ns)) if vars(ns)[k] is not mods[k]}
    if clash:
        raise RuntimeError(f"nazwa modułu i nazwa w module: {sorted(clash)}")
    vars(ns).update(mods, hoststats=main)
    return ns
