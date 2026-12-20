"""Audit page „Wdrożenia i klasa C” (HOM-580): how far every deploy/<x> is from a safe automatic deploy.

Curated: .ai/modules/homepage/kod/audyt-budowa/wdrozenia.json (stages of HOM-579, agent-permission folders, repo path rules
with their target class, target pipeline diagram). Computed on every build, from the repo only:
- deploy/*/                       one row per folder
- .ai/platform/services/pve-op/kod/policy.toml       [apps] stacks (app-deploy) and [deploy] components (pve-op deploy)
- .ai/platform/services/smoke/kod/smoke.py STACKS   which rows have smoke checks
- .ai/platform/engine/pr-flow/kod/automerge         classify(): who merges a change today (A/B agent, C/none owner)
- .ai/platform/services/pve-op/kod/pve-op            `deploy-rollback` in its help: components roll back (HOM-581)
Template: .ai/modules/homepage/kod/audyt-budowa/wdrozenia.html, written to .ai/modules/homepage/kod/audyt/fabryka.html (the Homepage
manifest is at the pve-op limit of 40 files, so this page took the file of „Ciemna fabryka”, whose
diagram now lives in przypadki.html#fabryka).
"""
import importlib.machinery
import importlib.util
import json
import sys
import tomllib
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[5] / ".ai/platform/services/smoke/kod"))
import stosy  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PLIK = "fabryka.html"


def ma_pliki(folder):
    """False for a leftover of a moved or deleted stack that holds only __pycache__ (HOM-1365)."""
    return any(f.is_file() and "__pycache__" not in f.relative_to(folder).parts for f in folder.rglob("*"))


def katalogi(root):
    """{name: folder} of every directory a resolver pattern holds; a new copy wins (HOM-1117)."""
    names = {p.relative_to(root).parts[pat.split("/").index("{x}")]
             for pat in stosy.KORZENIE for p in root.glob(pat.format(x="*")) if p.is_dir() and ma_pliki(p)}
    return {n: root / stosy.katalog(n, root=root) for n in sorted(names)}


def _automerge():
    path = ROOT / ".ai/platform/engine/pr-flow/kod/automerge"  # HOM-1810: new place first
    if not path.exists():
        path = ROOT / "scripts/agent/automerge"
    loader = importlib.machinery.SourceFileLoader("automerge_audyt", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def _smoke_stacks():
    sys.path.insert(0, str(ROOT / ".ai/platform/services/smoke/kod"))
    try:
        import smoke
    finally:
        sys.path.pop(0)
    return {name: len(checks) for name, checks in smoke.STACKS.items()}


def _deploy_rollback():
    """True once pve-op has `deploy-rollback` (HOM-581, class C): components get rolled back."""
    return "deploy-rollback <component>" in (ROOT / ".ai/platform/services/pve-op/kod/pve-op").read_text(encoding="utf-8")


def _who(cls):
    return "agent" if cls in ("A", "B") else "Ty"


def lampa(stan, tekst):
    """stan: ok (works without the owner), czesc (partly), ty (needs the owner), brak (missing)."""
    return {"stan": stan, "tekst": tekst}


def wiersz(name, policy, smoke, am, permissions):
    apps, comps = set(policy["apps"]["stacks"]), set(policy["deploy"]["components"])
    manifest = ROOT / stosy.manifest(name, root=ROOT)
    ct = json.loads(manifest.read_text(encoding="utf-8")).get("ct") if manifest.exists() else None
    checks = smoke.get(name, 0)
    if name in apps:
        rodzaj, gdzie = "stos", f"CT {ct}" if ct else "?"
        wdr = lampa("ok", "app-deploy")
        wyc = lampa("ok", "wdroz.py cofa, gdy smoke padnie") if checks else lampa("czesc", "gdy kontener nie wstanie")
        samo = lampa("czesc", "tylko obrazy od Renovate")
    elif name in comps:
        rodzaj, gdzie = "komponent", "pve-op deploy"
        wdr = lampa("ok", "wdroz.py → pve-op deploy")
        if not _deploy_rollback():
            wyc = lampa("czesc", "gdy instalacja padnie")
        elif checks:
            wyc = lampa("ok", "wdroz.py cofa, gdy smoke padnie")
        else:
            wyc = lampa("czesc", "gdy jednostka nie wstanie")
        samo = lampa("brak", "nie")
    else:
        rodzaj, gdzie = "ręczny", "ręcznie"
        wdr = lampa("ty", "ręcznie")
        wyc = lampa("brak", "brak")
        samo = lampa("brak", "nie")
    smk = lampa("ok", f"{checks} " + ("kontrola" if checks == 1 else "kontrole" if checks < 5 else "kontroli")) \
        if checks else lampa("brak", "brak")
    cls = am.classify(f"{stosy.katalog(name, root=ROOT)}/plik")
    if cls in ("A", "B"):
        dzis = lampa("ok", "agent")
    else:
        dzis = lampa("ty", "Ty")
    if name in permissions:
        cel = lampa("ty", "Ty: uprawnienia agenta")
    elif checks and rodzaj != "ręczny":
        cel = lampa("ok", "agent")
    else:
        cel = lampa("czesc", "agent, gdy dostanie smoke i potok")
    gotowe = all(x["stan"] == "ok" for x in (wdr, smk, wyc, samo))
    return {"nazwa": name, "rodzaj": rodzaj, "gdzie": gdzie, "lampy": [wdr, smk, wyc, samo, dzis],
            "cel": cel, "gotowe": gotowe, "ty_dzis": dzis["stan"] == "ty",
            "uprawnienia": name in permissions}


def page():
    data = json.loads((HERE / "wdrozenia.json").read_text(encoding="utf-8"))
    policy = tomllib.loads((ROOT / ".ai/platform/services/pve-op/kod/policy.toml").read_text(encoding="utf-8"))
    smoke, am = _smoke_stacks(), _automerge()
    permissions = set(data.pop("uprawnienia"))
    names = [n for n in katalogi(ROOT) if not n.startswith(".")]
    order = {"stos": 0, "komponent": 1, "ręczny": 2}
    rows = sorted((wiersz(n, policy, smoke, am, permissions) for n in names),
                  key=lambda r: (order[r["rodzaj"]], r["nazwa"]))
    paths = []
    for s in data.pop("sciezki"):
        cls = am.classify(s["przyklad"])
        paths.append(dict(s, dzis=cls or "C", kto_dzis=_who(cls), kto_cel=_who(s["docelowo"])))
    diagram = data.pop("diagram")
    return dict(
        data,
        plik=PLIK,
        _szablon=HERE / "wdrozenia.html",
        wiersze=rows,
        sciezki=paths,
        kolumny=["Wdrożenie", "Smoke", "Wycofanie", "Samo po scaleniu", "Kto scala dziś"],
        diagramy=[{"tytul": "Docelowy potok po scaleniu",
                   "opis": "Tak ma wyglądać każde wdrożenie po zadaniach 1–3. Twoja ręka pojawia się tylko wtedy, "
                           "gdy nie działa nawet wycofanie.",
                   "mermaid": diagram}],
    )
