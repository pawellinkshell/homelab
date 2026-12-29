"""Audit page „Wdrożenia i klasa C” (HOM-580): how far every deploy/<x> is from a safe automatic deploy.

Curated: .ai/platform/services/audit/kod/deployments.json (stages of HOM-579, agent-permission folders, repo path rules
with their target class, target pipeline diagram). Computed on every build, from the repo only:
- deploy/*/                       one row per folder
- .ai/platform/services/pve-op/kod/policy.toml       [apps] stacks (app-deploy) and [deploy] components (pve-op deploy)
- .ai/platform/services/smoke/kod/smoke.py STACKS   which rows have smoke checks ("NOP:" ones do not count)
- <unit>/deploy-exception.yaml     units pve-op does not deploy, with the reason (HOM-2017)
- .ai/platform/engine/pr-flow/kod/automerge         classify(): who merges a change today (A/B agent, C/none owner)
- .ai/platform/services/pve-op/kod/pve-op            `deploy-rollback` in its help: components roll back (HOM-581)
Template: .ai/platform/services/audit/kod/deployments.html, written to .ai/platform/services/audit/kod/www/factory.html (it took
the file of „Ciemna fabryka”, whose
diagram now lives in cases.html#fabryka).
"""
import importlib.machinery
import importlib.util
import json
import sys
import tomllib
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[5] / ".ai/platform/services/smoke/kod"))
import stosy  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[5] / ".ai/platform/engine/okf/kod"))
import module_contracts  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PLIK = "factory.html"


def ma_pliki(folder):
    """False for a leftover of a moved or deleted stack that holds only __pycache__ (HOM-1365)."""
    return any(f.is_file() and "__pycache__" not in f.relative_to(folder).parts for f in folder.rglob("*"))


def katalogi(root):
    """{name: folder} of every directory a resolver pattern holds; a new copy wins (HOM-1117)."""
    names = {p.relative_to(root).parts[pat.split("/").index("{x}")]
             for pat in stosy.KORZENIE for p in root.glob(pat.format(x="*")) if p.is_dir() and ma_pliki(p)}
    return {n: root / stosy.katalog(n, root=root) for n in sorted(names)}


def jednostki(root):
    """[(row label, name, folder)] of every unit folder. katalogi() hides a unit that shares its name with
    an earlier root (langfuse: module, engine part, compute host); here each folder is a row (HOM-2017)."""
    rows = [(n, n, d) for n, d in katalogi(root).items()]
    seen = {d for _, _, d in rows}
    for pat in stosy.KORZENIE:
        for p in sorted(root.glob(pat.format(x="*"))):
            if p.is_dir() and ma_pliki(p) and p not in seen:
                parts = p.relative_to(root).parts
                i = pat.split("/").index("{x}")
                rows.append((f"{parts[i]} ({'/'.join(parts[1:i])})", parts[i], p))
    return rows


def _automerge():
    path = ROOT / ".ai/platform/engine/pr-flow/kod/automerge"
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
    # HOM-2015: a "NOP:" check always SKIPs, so it can never fail and is no control
    return {name: sum(not label.startswith("NOP:") for label, _ in checks) for name, checks in smoke.STACKS.items()}


def _deploy_rollback():
    """True once pve-op has `deploy-rollback` (HOM-581, class C): components get rolled back."""
    return "deploy-rollback <component>" in (ROOT / ".ai/platform/services/pve-op/kod/pve-op").read_text(encoding="utf-8")


def _who(cls):
    return "agent" if cls in ("A", "B") else "Ty"


def lampa(stan, tekst):
    """stan: ok (works without the owner), czesc (partly), ty (needs the owner), brak (missing),
    uzas (absent on purpose, a deploy-exception.yaml says why: neither green nor missing)."""
    return {"stan": stan, "tekst": tekst}


def _kontrole(checks):
    return f"{checks} " + ("kontrola" if checks == 1 else "kontrole" if checks < 5 else "kontroli")


def wiersz_wyjatku(label, folder, record, smoke, am, permissions):
    """Row of a unit with a valid deploy-exception.yaml. "gotowe" stays False: justified is not done."""
    policy, smk = record["policy"], record["smoke"]
    dzis = lampa("ok", "agent") if am.classify(f"{folder}/plik") in ("A", "B") else lampa("ty", "Ty")
    return {"nazwa": label, "rodzaj": "wyjątek", "gdzie": "poza pve-op",
            "lampy": [dict(lampa("uzas", "inną drogą"), powod=policy["deployed_by"]),
                      dict(lampa("uzas", "brak kontroli, uzasadniony"), powod=smk["none"]) if "none" in smk
                      else lampa("ok", f"{_kontrole(smoke[smk['stack']])} ({smk['stack']})"),
                      dict(lampa("czesc", "ręcznie, według opisu"), powod=record["rollback"]),
                      dict(lampa("uzas", "nie przez pve-op"), powod=policy["none"]), dzis],
            "cel": dzis, "gotowe": False, "braki": False, "ty_dzis": dzis["stan"] == "ty",
            "uprawnienia": label in permissions}


def wiersz(name, policy, smoke, am, permissions, label=None, folder=None):
    """folder: only for a unit whose name belongs to another folder; policy and smoke are not about it."""
    apps, comps = set(policy["apps"]["stacks"]), set(policy["deploy"]["components"])
    if folder:
        apps, comps, smoke = set(), set(), {}
    folder = folder or stosy.katalog(name, root=ROOT)
    label = label or name
    manifest = ROOT / folder / "manifest.json"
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
    smk = lampa("ok", _kontrole(checks)) if checks else lampa("brak", "brak")
    cls = am.classify(f"{folder}/plik")
    if cls in ("A", "B"):
        dzis = lampa("ok", "agent")
    else:
        dzis = lampa("ty", "Ty")
    if label in permissions:
        cel = lampa("ty", "Ty: uprawnienia agenta")
    elif checks and rodzaj != "ręczny":
        cel = lampa("ok", "agent")
    else:
        cel = lampa("czesc", "agent, gdy dostanie smoke i potok")
    gotowe = all(x["stan"] == "ok" for x in (wdr, smk, wyc, samo))
    return {"nazwa": label, "rodzaj": rodzaj, "gdzie": gdzie, "lampy": [wdr, smk, wyc, samo, dzis],
            "cel": cel, "gotowe": gotowe, "braki": not gotowe, "ty_dzis": dzis["stan"] == "ty",
            "uprawnienia": label in permissions}


def page():
    data = json.loads((HERE / "deployments.json").read_text(encoding="utf-8"))
    policy = tomllib.loads((ROOT / ".ai/platform/services/pve-op/kod/policy.toml").read_text(encoding="utf-8"))
    smoke, am = _smoke_stacks(), _automerge()
    permissions = set(data.pop("uprawnienia"))
    # an invalid record is left out here, so its unit shows as missing; module_contracts.py fails on it in run_checks.py
    records, _ = module_contracts.load_exceptions(ROOT)
    order = {"stos": 0, "komponent": 1, "wyjątek": 2, "ręczny": 3}
    rows = []
    for label, name, d in jednostki(ROOT):
        folder = d.relative_to(ROOT).as_posix()
        record = records.get(folder.removesuffix("/kod"))
        if name.startswith("."):
            continue
        rows.append(wiersz_wyjatku(label, folder, record, smoke, am, permissions) if record else
                    wiersz(name, policy, smoke, am, permissions, label, None if label == name else folder))
    rows.sort(key=lambda r: (order[r["rodzaj"]], r["nazwa"]))
    paths = []
    for s in data.pop("sciezki"):
        cls = am.classify(s["przyklad"])
        paths.append(dict(s, dzis=cls or "C", kto_dzis=_who(cls), kto_cel=_who(s["docelowo"])))
    diagram = data.pop("diagram")
    return dict(
        data,
        plik=PLIK,
        _szablon=HERE / "deployments.html",
        wiersze=rows,
        sciezki=paths,
        kolumny=["Wdrożenie", "Smoke", "Wycofanie", "Samo po scaleniu", "Kto scala dziś"],
        diagramy=[{"tytul": "Docelowy potok po scaleniu",
                   "opis": "Tak ma wyglądać każde wdrożenie po zadaniach 1–3. Twoja ręka pojawia się tylko wtedy, "
                           "gdy nie działa nawet wycofanie.",
                   "mermaid": diagram}],
    )
