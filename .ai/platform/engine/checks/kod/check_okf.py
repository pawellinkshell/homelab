#!/usr/bin/env python3
"""Check the OKF knowledge cards in .ai/okf/ (OKF v0.3, HOM-450) and the narrow agent
folders (HOM-380, HOM-1457): .ai/platform/services/<s>/agent/ and .ai/modules/<s>/,
.ai/platform/engine/<s>/, .ai/infra/compute/<s>/ with agent/ (HOM-1794).
The bundle root is .ai/ (root index.md with okf_version "0.3").

Errors:
- a card without frontmatter (YAML mapping) or without a required key (type,
  description, code_refs, docs, generated with by and at, stale_after), or over 60 lines (an agent: card.md + generated.md over 14 KiB),
- stale_after not in the date form "YYYY-MM-DD" (HOM-508, okf validate warns on a date-time);
- the v0.2 key `updated` (replaced by generated.at) or `moved_to` (replaced by
  status: deprecated + superseded_by),
- generated.at not a UTC instant YYYY-MM-DDTHH:MM:SSZ, an actor that is neither
  <producer>/<version> nor <scheme>:<id>, a verified event without by and at,
- a status outside draft/stable/deprecated, a deprecated card without a
  superseded_by that resolves to a file, superseded_by without status deprecated,
- a relative .md link in a card body that resolves to no file,
- an @/ or okf: link, superseded_by, code_refs or docs entry that does not resolve
  (.ai/platform/engine/okf/kod/refs.py, HOM-892); the bundle includes .ai/{infra,platform,domains,modules},
- tiers (HOM-871): cards .ai/{infra,platform}/**/card.md, .ai/{domains,modules}/<x>/card.md (id
  <root>/<path>, listed in the okf index by its path, no `domain`); a file under .ai/modules/<A>/ naming another
  module (okf:modules/<B>, .ai/modules/<B>/, a relative link there), a
  module agent/events.yaml with consumers/producer, a domain without wiring.yaml and its
  `modules:` list (HOM-2008), a module in no such list or in two, a module that names its domain
  (`parent:` in card.md, `domain:` in agent.yaml), a domain card without
  .ai/domains/<d>/domena.yaml, a domain wiring.yaml naming a module that is not its child; root cards .ai/{infra,platform}/card.md (id
  infra, platform; HOM-904), a card.md directly in .ai/domains/ or .ai/modules/,
- the bundle root .ai/index.md without okf_version "0.3", an index.md below it with
  frontmatter, a log.md with frontmatter or a date heading other than YYYY-MM-DD,
- a card missing from index.md, or an index link to a missing card,
- .ai/okf/index.md not equal to the output of .ai/platform/engine/okf/kod/indeks.py (HOM-1113; fix: --write),
- a code_refs entry that matches no tracked file,
- a changed file (vs --base) inside a card's code_refs while that card did not
  change, unless a commit in the range carries "OKF-unchanged: <id>" (or "all"),
- a card past stale_after that the change touches (the card or its code_refs).
- a card changed vs the merge base and present there whose generated.at is not strictly
  newer (HOM-732; not demanded when the base value was already later than its commit, HOM-1608);
  a change of only `verified`, a new card and Renovate pass,
- a changed or new card whose generated.at is more than FUTURE_TOLERANCE ahead of now (UTC,
  HOM-1608).
- a narrow agent (a platform agent folder, a module with agent/agent.yaml) without card.md,
  agent.yaml, events.yaml or invariants.yaml, a YAML file there that does not parse or whose
  `service:` is not the folder name, an agent.yaml without `kind:` service, host or gate
  (HOM-512), or a domain file listing a service with no agent folder (HOM-1457).
- module leaves (HOM-1989): the start context `kontekst` builds for a module, before trimming and
  without agent memory, over 16 KiB of characters or 8 000 est_tokens, or with a file left out by
  the size limit; an agent/AGENT.md or deploy/DEPLOY.md of a module without its frontmatter (type,
  description) and H2 sections, unless leaf_known.json lists it (that list only shrinks).
- agent memory (HOM-452): a card in .ai/okf/decisions/ or .ai/okf/policies/ (id
  decisions/<x>, policies/<x>) whose type is not Decision/Policy, without description,
  generated or sources (list of {id, resource}; OKF v0.3 resolution, HOM-508: a path resolves
  from the card's directory, / from .ai/, and must be a tracked file inside .ai/; a repo file
  outside .ai/ is this repo's .../blob/main/<path> URL of a tracked file), or missing from its folder's index.md; code_refs, docs and
  stale_after are optional there, but checked like any card when present. The same rules hold
  for .ai/platform/{decisions,policies}/<x>.md (HOM-1013; id platform/decisions/<x>,
  platform/policies/<x>, listed in that folder's index.md); a card.md below those folders fails.
- claims (HOM-455, .ai/platform/engine/okf/kod/claims.py): a [^c-..] footnote without a sources entry with
  x-homelab-sha or the reverse, a bad resource; a claim not ok (changed, moved, missing) when
  the change touches its card or its evidence file.
Warnings: a claim not ok that the change does not touch (always for Renovate); stale_after within 14 days, or past it on cards the change does not touch; the
a file a module agent reads (`context`, `reference`; not README.md) with over 0.5% Polish letters;
the summary of `okf validate .ai --scorecard` when the pinned okf binary is installed (CT 103,
HOM-452; OKF_SCORECARD=0 turns it off).

No network, no third-party modules: the frontmatter is read with
.ai/platform/engine/okf/kod/miniyaml.py (the YAML subset the cards use, one-line flow mappings included).
"""
import argparse
import datetime as dt
import fnmatch
import glob
import json
import math
import os
import posixpath
import re
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))
OKF_PATH = os.path.join(ROOT, ".ai/platform/engine/okf/kod")
sys.path.insert(0, OKF_PATH)
import miniyaml  # noqa: E402
import claims as claims_mod  # noqa: E402
import refs as ref_mod  # noqa: E402

CARDS_DIR = ".ai/okf"
DOMAINS_DIR = ".ai/domains"
DOMAIN_FILE = "domena.yaml"  # HOM-1571: .ai/domains/<d>/domena.yaml
WIRING_FILE = "wiring.yaml"
MODULES_LINE = re.compile(r"(?m)^modules:\s*\[.*\]\s*(#.*)?$")
AGENT_YAML = ("agent.yaml", "events.yaml", "invariants.yaml")
# HOM-512: one folder schema for every narrow agent, told apart by kind
# (decisions/agent-per-responsibility).
AGENT_KINDS = ("service", "host", "gate")
BUNDLE = ".ai"
OKF_VERSION = "0.3"
DEPRECATED_REQUIRED = ("type", "description", "superseded_by", "generated")
RESERVED = ("index.md", "log.md")
REQUIRED = ("type", "description", "code_refs", "docs", "generated", "stale_after")
STATUSES = ("draft", "stable", "deprecated")
V02_KEYS = {"updated": "generated: {by: <actor>, at: YYYY-MM-DDTHH:MM:SSZ}",
            "moved_to": "status: deprecated + superseded_by: <relative path>"}
GENERATED_AT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
ACTOR = re.compile(r"^([^\s/:]+/\S+|[A-Za-z][A-Za-z0-9+.-]*:\S+)$")
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")  # stale_after form (HOM-508)
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
CROSS_CUTTING = "cross-cutting"
SECTION = re.compile(r"^## .*\(`([a-z0-9-]+)`\)\s*$|^## (Cross-cutting)\s*$")
MAX_LINES = 60
# Byte budget of one agent (HOM-517, decision agent-per-responsibility): card.md + generated.md of a
# narrow agent. Over it the agent owns too much: split it or move a narrow part to its own OKF card.
# 14 KiB = above the largest agents after the split (bramka ~12.8 KB), below the old outliers.
AGENT_MAX_BYTES = 14 * 1024
AGENT_BUDGET_FILES = ("card.md", "generated.md")
# Module leaves (HOM-1989, .ai/platform/standards/agent-factory/README.md): the block of `kontekst`.
LEAF_CHARS = 16 * 1024
LEAF_TOKENS = 8000
LEAF_KNOWN = ".ai/platform/engine/checks/kod/leaf_known.json"
LEAF_FORMAT = {  # file in the module: (type, required H2 in this order, optional H2)
    "agent/AGENT.md": ("Agent", ["Role", "Steps", "Escalate"], []),
    "deploy/DEPLOY.md": ("Deploy", ["Deploy", "Verify", "Rollback"], ["Traps"]),
}
WARN_DAYS = 14
WAIVER = re.compile(r"^OKF-unchanged:\s*(.+)$", re.M)
# Agent memory (HOM-452): owner decisions and durable agent rules, one sub-bundle each.
MEMORY_DIRS = {"decisions": "Decision", "policies": "Policy"}
MEMORY_REQUIRED = ("type", "description", "generated", "sources")
# HOM-1013: the same two sub-bundles under .ai/platform/ (T3b), flat like the .ai/okf ones.
PLATFORM_MEMORY = "platform"
# Modular monolith tiers (HOM-867, T1b HOM-871): a module names events, not modules (Invariant 1).
NAMES_MODULE = re.compile(r"okf:modules/([A-Za-z0-9_-]+)|\.ai/modules/([A-Za-z0-9_-]+)/")
WIRING_KEYS = ("consumers", "producer")


def memory_dir(cid):
    """The memory folder of a card id (decisions/policies, also under platform/), or None."""
    parts = cid.split("/")
    if len(parts) == 3 and parts[0] == PLATFORM_MEMORY:
        parts = parts[1:]
    return parts[0] if len(parts) == 2 and parts[0] in MEMORY_DIRS else None


def memory_root(cid):
    """Folder that holds the decisions/ or policies/ sub-bundle of a memory card id."""
    return f"{BUNDLE}/{PLATFORM_MEMORY}" if cid.startswith(PLATFORM_MEMORY + "/") else CARDS_DIR


def platform_memory_path(parts):
    """True for repo path parts at or below .ai/platform/{decisions,policies}/."""
    return len(parts) >= 4 and parts[:2] == [BUNDLE, PLATFORM_MEMORY] and parts[2] in MEMORY_DIRS


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], check=True, capture_output=True, text=True).stdout


def split_frontmatter(text):
    """Return (frontmatter text or None, body, line number where the body starts)."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != "---" or "---" not in lines[1:]:
        return None, text, 1
    end = lines.index("---", 1)
    return "\n".join(lines[1:end]), "\n".join(lines[end + 1:]), end + 2


def parse_card(text):
    """Return (frontmatter dict or None, error or None)."""
    block, _, _ = split_frontmatter(text)
    if block is None:
        return None, "no frontmatter block (--- ... ---)"
    try:
        fm = miniyaml.loads(block) if block.strip() else {}
    except ValueError as e:
        return None, f"frontmatter does not parse as YAML: {e}"
    if not isinstance(fm, dict):
        return None, "frontmatter is not a YAML mapping"
    return {k: (v if isinstance(v, (list, dict)) or v is None else str(v)) for k, v in fm.items()}, None


def parse_instant(value):
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    try:
        t = dt.datetime.fromisoformat(v)
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def matches(path, pattern):
    return path == pattern or fnmatch.fnmatchcase(path, pattern)


def card_file(cid):
    """Repo path of a card id: <id> in .ai/okf, a tier card in its folder."""
    if memory_dir(cid) and tier_id(cid):  # platform/{decisions,policies}/<x> is a flat file (HOM-1013)
        return f"{BUNDLE}/{cid}.md"
    if tier_id(cid):
        return f"{BUNDLE}/{cid}/card.md"
    return f"{CARDS_DIR}/{cid}.md"


def tier_id(cid):
    """True for a card of a modular monolith root (id <root>/<path>, as in okf:<root>/<path>)."""
    return cid in ref_mod.TIER0 or (cid.split("/", 1)[0] in ref_mod.ROOTS and "/" in cid)


def card_id(path):
    """Card id of a repo path, or None when the path is not a card."""
    parts = path.split("/")
    if len(parts) == 3 and parts[0] == BUNDLE and parts[1] in ref_mod.TIER0 and parts[2] == "card.md":
        return parts[1]  # root card .ai/infra/card.md, .ai/platform/card.md (HOM-904)
    if platform_memory_path(parts) and parts[-1] != "card.md":
        flat = len(parts) == 4 and path.endswith(".md") and parts[3] not in RESERVED
        return f"{PLATFORM_MEMORY}/{parts[2]}/{parts[3][:-3]}" if flat else None
    if platform_memory_path(parts) and len(parts) > 4:
        return None  # a folder card there is an error (validate_tiers)
    if (len(parts) >= 4 and parts[0] == BUNDLE and parts[1] in ref_mod.ROOTS and parts[-1] == "card.md"
            and (parts[1] in ("infra", "platform") or len(parts) == 4)):
        return "/".join(parts[1:-1])  # infra/**, platform/**, domains/<d>, modules/<m> (HOM-871)
    if path.startswith(CARDS_DIR + "/") and path.endswith(".md") and path.count("/") == 2:
        return path[len(CARDS_DIR) + 1:-3]
    if (path.startswith(CARDS_DIR + "/") and path.endswith(".md") and len(parts) == 4
            and parts[2] in MEMORY_DIRS and parts[3] not in RESERVED):
        return f"{parts[2]}/{parts[3][:-3]}"
    return None


UNIT_AGENT_ROOTS = ("modules", "platform/engine", "infra/compute")  # card in <unit>/, YAML in agent/ (HOM-1794)


def agent_homes(root=ROOT, twice=None):
    """{service: (knowledge dir, agent dir)} of every narrow agent: .ai/platform/services/<s>/agent/
    (both) and <unit>/ with agent/agent.yaml in UNIT_AGENT_ROOTS (HOM-1457, HOM-1794); the first
    root wins, a name found again goes to the list `twice`."""
    out = {}
    def put(s, home):
        if s in out and twice is not None:
            twice.append(s)
        out.setdefault(s, home)
    for r in UNIT_AGENT_ROOTS:
        for y in sorted(glob.glob(os.path.join(root, BUNDLE, *r.split("/"), "*", "agent", "agent.yaml"))):
            m = os.path.basename(os.path.dirname(os.path.dirname(y)))
            put(m, (f"{BUNDLE}/{r}/{m}", f"{BUNDLE}/{r}/{m}/agent"))
    for d in sorted(glob.glob(os.path.join(root, BUNDLE, "platform", "services", "*", "agent"))):
        if os.path.isdir(d):
            s = os.path.basename(os.path.dirname(d))
            put(s, (f"{BUNDLE}/platform/services/{s}/agent",) * 2)
    return out


def _read_card(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    fm, err = parse_card(text)
    return fm, len(text.rstrip("\n").split("\n")), err


def load_cards(root=ROOT):
    """Return {id: (frontmatter or None, line count, error or None)}."""
    cards = {}
    d = os.path.join(root, CARDS_DIR)
    for name in sorted(os.listdir(d)):
        if not name.endswith(".md") or name in RESERVED:
            continue
        cards[name[:-3]] = _read_card(os.path.join(d, name))
    for sub in MEMORY_DIRS:
        sd = os.path.join(d, sub)
        for name in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
            if name.endswith(".md") and name not in RESERVED:
                cards[f"{sub}/{name[:-3]}"] = _read_card(os.path.join(sd, name))
    for rel in tier_files(root):
        cid = card_id(rel)
        if cid in cards:  # .ai/okf/infra.md vs .ai/infra/card.md (HOM-904)
            cards[cid] = (None, 0, f"card id {cid} is also {CARDS_DIR}/{cid}.md: rename one of them")
        elif cid:
            cards[cid] = _read_card(os.path.join(root, rel))
    return cards


def tier_files(root=ROOT, top=None):
    """Repo paths of every file under .ai/<root> (all four roots, or only `top`), sorted; stack code in
    .ai/modules/<x>/kod/ (D12) is code, not knowledge (HOM-1254)."""
    out = []
    for t in [top] if top else ref_mod.ROOTS:
        for d, dirs, names in os.walk(os.path.join(root, BUNDLE, t)):
            dirs.sort()
            if t == "modules" and "kod" in dirs and os.path.dirname(d) == os.path.join(root, BUNDLE, t):
                dirs.remove("kod")
            rel = os.path.relpath(d, root).replace(os.sep, "/")
            out += [f"{rel}/{n}" for n in sorted(names)]
    return out


def index_links(root=ROOT):
    path = os.path.join(root, CARDS_DIR, "index.md")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        text = f.read()
    links = re.findall(r"\]\(([^)/]+)\.md\)", text)
    links += re.findall(rf"\]\(\.\./((?:{'|'.join(ref_mod.ROOTS)})(?:/[^)]+)?)/card\.md\)", text)  # tier cards
    # a memory card is listed in its own folder's index.md, in .ai/okf/ or .ai/platform/ (HOM-1013)
    for base, prefix in ((CARDS_DIR, ""), (f"{BUNDLE}/{PLATFORM_MEMORY}", PLATFORM_MEMORY + "/")):
        for sub in MEMORY_DIRS:
            sub_index = os.path.join(root, base, sub, "index.md")
            if os.path.exists(sub_index):
                with open(sub_index, encoding="utf-8") as f:
                    links += [f"{prefix}{sub}/{x}" for x in re.findall(r"\]\(([^)/]+)\.md\)", f.read())]
    return links


def domain_files(root=ROOT):
    """{domain: repo path of its .ai/domains/<d>/domena.yaml} (HOM-1571)."""
    ddir = os.path.join(root, DOMAINS_DIR)
    return {d: f"{DOMAINS_DIR}/{d}/{DOMAIN_FILE}" for d in sorted(os.listdir(ddir))
            if os.path.isfile(os.path.join(ddir, d, DOMAIN_FILE))} if os.path.isdir(ddir) else {}


def domain_modules(root=ROOT, errors=None):
    """{domain: child modules}, from the top-level `modules:` of each .ai/domains/<d>/wiring.yaml: the
    one place that says which domain a module belongs to (HOM-2008). A file without the list counts as
    empty and is reported in `errors`."""
    errors, out = [] if errors is None else errors, {}
    for d in domain_files(root):
        p, out[d] = f"{DOMAINS_DIR}/{d}/{WIRING_FILE}", []
        if not os.path.isfile(os.path.join(root, p)):
            errors.append(f"{p} is missing: every domain lists its modules there ('modules: []' when it has none)")
            continue
        before = len(errors)
        data = _load_yaml(root, p, errors)
        with open(os.path.join(root, p), encoding="utf-8") as f:
            inline = MODULES_LINE.search(f.read())
        mods = data.get("modules") if isinstance(data, dict) else None
        if isinstance(mods, list) and inline:
            out[d] = [str(m) for m in mods]
        elif len(errors) == before:
            errors.append(f"{p}: needs a top-level one-line list 'modules: [..]' "
                          "(the hook macierz-akcji reads one line)")
    return out


def validate_services(root=ROOT):
    """Errors for the narrow agent folders and the domain files (HOM-380, HOM-1457). The domain in
    a platform agent.yaml follows the new domain model and may differ from the domain file: not compared."""
    errors, twice = [], []
    homes = agent_homes(root, twice)
    errors += [f"agent {s} has an agent folder in two roots: one name, one agent (HOM-1794)" for s in twice]
    for name, where in domain_files(root).items():
        try:
            data = miniyaml.load(os.path.join(root, where)) or {}
        except ValueError as e:
            errors.append(f"{where}: does not parse: {e}")
            continue
        if not isinstance(data, dict) or data.get("domain") != name:
            errors.append(f"{where}: needs top-level 'domain: {name}'")
            continue
        for s in data.get("services") or []:
            if str(s) not in homes:
                errors.append(f"{where}: service {s} has no agent folder "
                              f"({BUNDLE}/platform/services/{s}/agent/ or <unit>/agent/ in {BUNDLE}/"
                              f"{{{','.join(UNIT_AGENT_ROOTS)}}})")
    for s, (know, agent) in sorted(homes.items()):
        if not os.path.exists(os.path.join(root, know, "card.md")):
            errors.append(f"{know}/card.md missing (the knowledge card of agent {s})")
        for fname in AGENT_YAML:
            rel = f"{agent}/{fname}"
            path = os.path.join(root, rel)
            if not os.path.exists(path):
                errors.append(f"{rel} missing (an agent folder has {', '.join(AGENT_YAML)})")
                continue
            try:
                data = miniyaml.load(path) or {}
            except ValueError as e:
                errors.append(f"{rel}: does not parse: {e}")
                continue
            if not isinstance(data, dict) or data.get("service") != s:
                errors.append(f"{rel}: needs top-level 'service: {s}'")
            elif fname == "agent.yaml" and data.get("kind") not in AGENT_KINDS:
                errors.append(f"{rel}: needs top-level 'kind:' one of {', '.join(AGENT_KINDS)}")
        size = sum(os.path.getsize(os.path.join(root, know, f)) for f in AGENT_BUDGET_FILES
                   if os.path.exists(os.path.join(root, know, f)))
        if size > AGENT_MAX_BYTES:
            errors.append(f"{know}: card.md + generated.md = {size} bytes, limit {AGENT_MAX_BYTES}: "
                          "the agent owns too much, split it or move a narrow part to its own OKF card")
    return errors


def polish_share(text):
    return sum(ch in "ąćęłńóśźż" for ch in text.lower()) / max(len(text), 1)


def est_tokens(text):
    """Estimated tokens: 2.1 characters a token for English and code, 1.8 for Polish (HOM-1989)."""
    return math.ceil(len(text) / (1.8 if polish_share(text) > 0.005 else 2.1))


def _kontekst(root):
    loader = SourceFileLoader("kontekst", os.path.join(ROOT, ".ai/platform/engine/handoff/kod/kontekst"))
    k = module_from_spec(spec_from_loader("kontekst", loader))
    loader.exec_module(k)
    k._miniyaml()
    k.REPO = Path(root)
    return k


def leaf_sizes(root=ROOT):
    """(errors, warnings, {module: (chars, est_tokens)}) of the start context of every module agent."""
    errors, warnings, sizes = [], [], {}
    k = _kontekst(root)
    for name, (know, _) in sorted(agent_homes(root).items()):
        if not know.startswith(f"{BUNDLE}/modules/"):
            continue
        a = k.agent(name)
        target = [(name, "service", name)]
        block = k.build(target, max_chars=sys.maxsize, memory=False)  # before trimming
        sizes[name] = chars, tokens = len(block), est_tokens(block)
        if chars > LEAF_CHARS or tokens > LEAF_TOKENS:
            errors.append(f"{know}: start context {chars} characters, {tokens} est_tokens, limit {LEAF_CHARS} and "
                          f"{LEAF_TOKENS}: shorten its files or move one from context: to reference: in agent.yaml")
        if k.OMITTED in k.build(target, memory=False):
            errors.append(f"{know}: kontekst leaves a context file out (size limit)")
        for f in (a.get("context") or []) + (a.get("reference") or []):
            path = os.path.join(root, f)
            if not os.path.isfile(path):
                errors.append(f"{know}/agent/agent.yaml: no file {f}")
            elif os.path.basename(f) != "README.md":  # README.md is Polish by rule (HOM-76)
                with open(path, encoding="utf-8") as fh:
                    share = polish_share(fh.read())
                if share > 0.005:
                    warnings.append(f"{f}: {share:.1%} Polish letters, agent-facing files are English (HOM-76)")
    return errors, sorted(set(warnings)), sizes


def leaf_format(root=ROOT):
    """{path: error} of the module files in LEAF_FORMAT that miss their frontmatter or H2 sections."""
    out = {}
    for rel, (kind, need, optional) in LEAF_FORMAT.items():
        for path in sorted(glob.glob(os.path.join(root, BUNDLE, "modules", "*", *rel.split("/")))):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            fm, err = parse_card(text)
            body = re.sub(r"(?ms)^```.*?^```", "", split_frontmatter(text)[1])
            h2 = [h.strip() for h in re.findall(r"(?m)^## (.+)$", body)]
            if err:
                msg = err
            elif fm.get("type") != kind or not fm.get("description"):
                msg = f"frontmatter needs type: {kind} and a description"
            elif [h for h in h2 if h not in optional] != need:
                msg = f"H2 sections must be {', '.join(need)}" + (f" (optional: {', '.join(optional)})" if optional else "")
            else:
                continue
            out[os.path.relpath(path, root).replace(os.sep, "/")] = msg
    return out


def leaf_format_errors(found, known):
    return ([f"{p}: {msg}" for p, msg in sorted(found.items()) if p not in known]
            + [f"{p} is in {LEAF_KNOWN} but has no format error: remove the entry" for p in sorted(known) if p not in found])


def leaf_known(root=ROOT):
    with open(os.path.join(root, LEAF_KNOWN), encoding="utf-8") as f:
        return json.load(f)["known"]


def resolve(where, target):
    """Repo path of an OKF path field or link target written in file `where` (OKF v0.3:
    relative to the file's directory, a leading / from the bundle root .ai/)."""
    target = target.split("#", 1)[0]
    if target.startswith("/"):
        return posixpath.normpath(BUNDLE + target)
    return posixpath.normpath(posixpath.join(posixpath.dirname(where), target))


def exists(path, tracked, root=ROOT):
    return path in tracked or os.path.exists(os.path.join(root, path))


def ref_error(where, field, target, tracked, root=ROOT, label=None):
    """Error for an @/ or okf: target (HOM-892, .ai/platform/engine/okf/kod/refs.py) that does not resolve to a file."""
    path, err = ref_mod.resolve_ref(where, target, root)
    if err:
        return f"{label or where}: {field} {err}"
    if not exists(path, tracked, root):
        return f"{label or where}: {field} resolves to no file: {target} -> {path}"
    return None


def check_actor(where, field, value, errors):
    if not isinstance(value, str) or not ACTOR.match(value):
        errors.append(f"{where}: {field} must be an actor <producer>/<version> or "
                      f"<scheme>:<id> (e.g. claude-code/homelab, human:pawel): {value}")


def check_events(where, fm, errors):
    """generated (one event) and verified (a list, or one mapping) in OKF v0.3 form."""
    gen = fm.get("generated")
    if gen is not None:
        if not isinstance(gen, dict):
            errors.append(f"{where}: generated must be a mapping {{by: <actor>, at: <instant>}}")
        else:
            check_actor(where, "generated.by", gen.get("by"), errors)
            at = gen.get("at")
            if at is not None and not GENERATED_AT.fullmatch(str(at)):
                errors.append(f"{where}: generated.at must be YYYY-MM-DDTHH:MM:SSZ: {at}")
    ver = fm.get("verified")
    if ver is not None:
        for i, ev in enumerate(ver if isinstance(ver, list) else [ver]):
            if not isinstance(ev, dict) or not ev.get("by") or not ev.get("at"):
                errors.append(f"{where}: verified[{i}] needs by and at")
                continue
            check_actor(where, f"verified[{i}].by", ev["by"], errors)
            if not parse_instant(str(ev["at"])):
                errors.append(f"{where}: verified[{i}].at is not an ISO 8601 instant: {ev['at']}")


def validate(cards, links, tracked, root=ROOT):
    errors = []
    if links is None:
        errors.append(f"{CARDS_DIR}/index.md is missing")
        links = []
    for cid, (fm, n, err) in cards.items():
        where = card_file(cid)
        if err:
            errors.append(f"{where}: {err}")
            continue
        for key, repl in V02_KEYS.items():
            if key in fm:
                errors.append(f"{where}: '{key}' is OKF v0.2; use {repl}")
        check_events(where, fm, errors)
        status = fm.get("status")
        if status is not None and status not in STATUSES:
            errors.append(f"{where}: status must be one of {', '.join(STATUSES)}: {status}")
        if n > MAX_LINES:
            errors.append(f"{where}: {n} lines, limit {MAX_LINES}: split the card")
        mem = memory_dir(cid)
        if cid not in links:
            folder = f"{memory_root(cid)}/{mem}" if mem else CARDS_DIR
            errors.append(f"{where}: not listed in {folder}/index.md")
        sup = fm.get("superseded_by")
        if sup and status != "deprecated":
            errors.append(f"{where}: superseded_by needs status: deprecated")
        if status == "deprecated":
            # a pointer to the card's new place (HOM-380, HOM-450): no code_refs, no staleness
            missing = [k for k in DEPRECATED_REQUIRED if not fm.get(k)]
            if missing:
                errors.append(f"{where}: missing frontmatter keys: {', '.join(missing)}")
            if sup and ref_mod.is_ref(str(sup)):
                err = ref_error(where, "superseded_by", str(sup), tracked, root)
                errors += [err] if err else []
            elif sup and not exists(resolve(where, str(sup)), tracked, root):
                errors.append(f"{where}: superseded_by resolves to no file: {sup} -> {resolve(where, str(sup))}")
            continue
        required = MEMORY_REQUIRED if mem else [k for k in REQUIRED if not (k == "code_refs" and fm.get("type") == "Guide")]
        missing = [k for k in required if not fm.get(k)]
        if mem:
            errors += check_memory(where, mem, fm, tracked, root)
        if isinstance(fm.get("generated"), dict):
            missing += [f"generated.{k}" for k in ("by", "at") if not fm["generated"].get(k)]
        if missing:
            errors.append(f"{where}: missing frontmatter keys: {', '.join(missing)}")
        if fm.get("stale_after") and not parse_instant(fm["stale_after"]):
            errors.append(f"{where}: stale_after is not an ISO 8601 instant: {fm['stale_after']}")
        elif fm.get("stale_after") and not DATE_ONLY.match(str(fm["stale_after"])):
            errors.append(f"{where}: stale_after must be a date \"YYYY-MM-DD\" (start of day UTC, "
                          f"OKF v0.3 §5; okf validate warns on a date-time): {fm['stale_after']}")
        refs = fm.get("code_refs") or []
        if not isinstance(refs, list):
            errors.append(f"{where}: code_refs must be a list")
            refs = []
        for ref in refs:
            pattern = ref
            if ref_mod.is_ref(str(ref)):
                pattern, err = ref_mod.resolve_ref(where, str(ref), root)
                if err:
                    errors.append(f"{where}: code_refs {err}")
                    continue
            if not any(matches(p, pattern) for p in tracked):
                errors.append(f"{where}: code_refs entry matches no tracked file: {ref}")
        for doc in fm.get("docs") if isinstance(fm.get("docs"), list) else []:
            err = ref_error(where, "docs", str(doc), tracked, root) if ref_mod.is_ref(str(doc)) else None
            errors += [err] if err else []
    for link in links:
        if link not in cards:
            errors.append(f"{CARDS_DIR}/index.md: link to missing card {card_file(link)}")
    return errors


def check_memory(where, mem, fm, tracked, root=ROOT):
    """Decision/Policy rules (HOM-452): type matches the folder, sources point somewhere."""
    errors = []
    if fm.get("type") != MEMORY_DIRS[mem]:
        errors.append(f"{where}: a card in {mem}/ has type: {MEMORY_DIRS[mem]}")
    sources = fm.get("sources")
    if sources is None:
        return errors
    if not isinstance(sources, list) or not sources:
        return errors + [f"{where}: sources must be a list of {{id, resource}}"]
    for i, src in enumerate(sources):
        if not isinstance(src, dict) or not src.get("id") or not src.get("resource"):
            errors.append(f"{where}: sources[{i}] needs id and resource")
            continue
        res = str(src["resource"])
        errors += check_resource(where, f"sources[{i}]", res, tracked, root)
    return errors


def check_resource(where, field, res, tracked, root=ROOT):
    """A sources resource in OKF v0.3 form (HOM-508, SPEC §6.2): a path resolves from the file's
    directory (a leading / from the bundle root .ai/) and stays inside the bundle; a repo file
    outside .ai/ is the https URL of this repo, whose path must be a tracked file."""
    if SCHEME.match(res):
        base = claims_mod.repo_url(root)
        prefix = f"{base}/blob/main/" if base else None
        if prefix and res.startswith(prefix):
            path = res[len(prefix):].split("#", 1)[0]
            if not exists(path, tracked, root):
                return [f"{where}: {field} resource is no tracked file of this repo: {res}"]
        return []
    path = resolve(where, res)
    v02 = not res.startswith("/") and not exists(path, tracked, root) and exists(res.split("#", 1)[0], tracked, root)
    if v02 or (path != BUNDLE and not path.startswith(BUNDLE + "/")):
        return [f"{where}: {field} resource {res} resolves outside the bundle {BUNDLE}/ ({path}); "
                f"OKF v0.3 resolves a path from the file's directory: use /<path> inside {BUNDLE}/ "
                f"or the repo URL {claims_mod.repo_url(root) or '<origin>'}/blob/main/<path>"]
    if not exists(path, tracked, root):
        return [f"{where}: {field} resource is no tracked file: {res} -> {path}"]
    return []


def body_links(where, text, tracked, root=ROOT):
    """Errors for relative .md links in a body that resolve to no file."""
    errors = []
    _, body, first = split_frontmatter(text)
    in_code = False
    for i, line in enumerate(body.split("\n"), first):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if in_code:
            continue
        for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
            if ref_mod.is_ref(target):
                err = ref_error(where, "link", target, tracked, root, f"{where}:{i}")
                errors += [err] if err else []
                continue
            if SCHEME.match(target) or target.startswith("#"):
                continue
            path = resolve(where, target)
            if path.split("#")[0].endswith(".md") and not exists(path, tracked, root):
                errors.append(f"{where}:{i}: link resolves to no file: {target} -> {path}")
    return errors


def validate_bundle(tracked, root=ROOT):
    """OKF v0.3 bundle rules for .ai/: root index, sub-indexes, log.md, body links."""
    errors = []
    rpath = os.path.join(root, BUNDLE, "index.md")
    if not os.path.exists(rpath):
        errors.append(f"{BUNDLE}/index.md (bundle root) is missing")
    else:
        with open(rpath, encoding="utf-8") as f:
            fm, err = parse_card(f.read())
        if err or str((fm or {}).get("okf_version")) != OKF_VERSION:
            errors.append(f"{BUNDLE}/index.md: frontmatter needs okf_version: \"{OKF_VERSION}\"")
    files = [f"{CARDS_DIR}/{n}" for n in sorted(os.listdir(os.path.join(root, CARDS_DIR))) if n.endswith(".md")]
    for sub in MEMORY_DIRS:
        sd = os.path.join(root, CARDS_DIR, sub)
        if os.path.isdir(sd):
            files += [f"{CARDS_DIR}/{sub}/{n}" for n in sorted(os.listdir(sd)) if n.endswith(".md")]
    files += [f"{BUNDLE}/index.md"]
    files += [p for p in tier_files(root) if p.endswith(".md")]  # modular monolith roots (HOM-867, HOM-892)
    for path in files:
        full = os.path.join(root, path)
        if not os.path.exists(full):
            continue
        with open(full, encoding="utf-8") as f:
            text = f.read()
        name = posixpath.basename(path)
        if name in RESERVED and path != f"{BUNDLE}/index.md" and split_frontmatter(text)[0] is not None:
            errors.append(f"{path}: {name} below the bundle root has no frontmatter (OKF v0.3)")
        if name == "log.md":
            for h in re.findall(r"^## (.+)$", text, re.M):
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", h.strip()):
                    errors.append(f"{path}: log heading must be ## YYYY-MM-DD: {h}")
        errors += body_links(path, text, tracked, root)
    return errors


def domain_sections(root=ROOT):
    """{domain: index section} from .ai/domains/*/domena.yaml; a domain file with `parent`
    (e.g. documents -> papers-and-money) lives in its parent's section. Plus cross-cutting."""
    out = {CROSS_CUTTING: CROSS_CUTTING}
    for name, rel in domain_files(root).items():
        try:
            data = miniyaml.load(os.path.join(root, rel)) or {}
        except ValueError:
            continue
        if isinstance(data, dict):
            out[name] = str(data.get("parent") or name)
    return out


def index_sections(root=ROOT):
    """{card id: index section domain} from the `## <name> (`<domain>`)` headings (HOM-451)."""
    path = os.path.join(root, CARDS_DIR, "index.md")
    if not os.path.exists(path):
        return {}
    out, section = {}, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                m = SECTION.match(line.rstrip("\n"))
                section = (m.group(1) or CROSS_CUTTING) if m else None
                continue
            for target in re.findall(r"\]\(([^)\s#]+)\)", line):
                cid = card_id(posixpath.normpath(posixpath.join(CARDS_DIR, target)))
                if cid and section:
                    out.setdefault(cid, section)
    return out


def validate_domains(cards, root=ROOT):
    """Errors: a card without a known `domain`, or listed outside its domain's index section."""
    errors = []
    sections = domain_sections(root)
    placed = index_sections(root)
    for cid, (fm, _, err) in cards.items():
        if err or fm is None or (tier_id(cid) and not memory_dir(cid)):  # tier cards: validate_tiers
            continue
        where, dom = card_file(cid), fm.get("domain")
        if not dom:
            errors.append(f"{where}: frontmatter needs 'domain: <name>' "
                          f"({DOMAINS_DIR}/<name>/{DOMAIN_FILE} or {CROSS_CUTTING})")
            continue
        if dom not in sections:
            errors.append(f"{where}: domain {dom} has no {DOMAINS_DIR}/{dom}/{DOMAIN_FILE}")
            continue
        if cid in placed and placed[cid] != sections[dom]:
            errors.append(f"{where}: listed in index section `{placed[cid]}`, "
                          f"but its domain {dom} belongs in section `{sections[dom]}`")
    return errors


def _pairs(data):
    """Every (key, value) of a parsed YAML tree, at any depth."""
    if isinstance(data, dict):
        for k, v in data.items():
            yield k, v
            yield from _pairs(v)
    elif isinstance(data, list):
        for x in data:
            yield from _pairs(x)


def _named_modules(path, text):
    """{module: how it is named} for okf:modules/<m>, .ai/modules/<m>/ in the text, and relative links that resolve below one of those folders."""
    named = {}
    for m in NAMES_MODULE.finditer(text):
        named.setdefault(next(g for g in m.groups() if g), m.group(0))
    for target in LINK.findall(text):
        if ref_mod.is_ref(target) or SCHEME.match(target) or target.startswith("#"):
            continue
        q = resolve(path, target).split("/")
        if len(q) > 3 and q[:2] == [BUNDLE, "modules"]:
            named.setdefault(q[2], target)
    return named


def _load_yaml(root, path, errors):
    try:
        return miniyaml.load(os.path.join(root, path))
    except ValueError as e:
        errors.append(f"{path}: does not parse: {e}")
        return None


def validate_tiers(root=ROOT):
    """Tier rules of the modular monolith (HOM-867 T1b, HOM-871; .ai/okf-format.md „Local
    extensions”): a module names events, not modules (Invariant 1); consumers/producer only in
    the parent domain's wiring.yaml (D3), whose `modules:` is the only place that names the parent
    (HOM-2008); a domain card has its .ai/domains/<d>/domena.yaml."""
    errors, modules = [], set()
    domains = {p.split("/")[2] for p in tier_files(root, "domains") if card_id(p)}
    for t in ("domains", "modules"):  # only tier 0 has a root card (HOM-904)
        if os.path.isfile(os.path.join(root, BUNDLE, t, "card.md")):
            errors.append(f"{BUNDLE}/{t}/card.md: only tier 0 (infra, platform) has a root card; "
                          f"use {BUNDLE}/{t}/<name>/card.md")
    for p in tier_files(root, PLATFORM_MEMORY):
        parts = p.split("/")
        if platform_memory_path(parts) and len(parts) > 4 and parts[-1] == "card.md":
            errors.append(f"{p}: {'/'.join(parts[:3])}/ is flat: write the card as <name>.md there (HOM-1013)")
    for p in tier_files(root):
        cid = card_id(p)
        if not cid:
            continue
        fm = _read_card(os.path.join(root, p))[0] or {}
        head, name, parent = cid.split("/")[0], cid.split("/")[-1], fm.get("parent")
        if head == "modules":
            modules.add(name)
            agent = f"{BUNDLE}/modules/{name}/agent/agent.yaml"
            data = _load_yaml(root, agent, []) if os.path.isfile(os.path.join(root, agent)) else None  # parse: validate_services
            for where, key, found in ((p, "parent", parent),
                                      (agent, "domain", isinstance(data, dict) and "domain" in data)):
                if found:
                    errors.append(f"{where}: drop '{key}:', a module does not name its domain; "
                                  f"{DOMAINS_DIR}/<d>/{WIRING_FILE} lists it in modules: (HOM-2008)")
        elif parent and str(parent) not in domains:
            errors.append(f"{p}: parent {parent} has no card {BUNDLE}/domains/{parent}/card.md")
        if head == "domains" and not os.path.exists(os.path.join(root, DOMAINS_DIR, name, DOMAIN_FILE)):
            errors.append(f"{p}: domain {name} needs {DOMAINS_DIR}/{name}/{DOMAIN_FILE} (HOM-867)")
    for p in tier_files(root, "modules"):
        parts = p.split("/")
        if len(parts) < 4:
            continue
        try:
            with open(os.path.join(root, p), encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            continue
        for other, how in sorted(_named_modules(p, text).items()):
            if other != parts[2]:
                errors.append(f"{p}: module {parts[2]} names module {other} ({how}); "
                              "a module names events, not modules (Invariant 1, HOM-867)")
        if parts[3:] == ["agent", "events.yaml"]:
            keys = sorted({k for k, _ in _pairs(_load_yaml(root, p, errors)) if k in WIRING_KEYS})
            if keys:
                errors.append(f"{p}: {', '.join(keys)} belong in the parent domain's wiring.yaml, "
                              "not in a module (D3, Invariant 1)")
    children = domain_modules(root, errors)
    listed = [m for mods in children.values() for m in mods]
    for m in sorted(modules):
        if listed.count(m) != 1:
            errors.append(f"module {m} is in {'more than one' if m in listed else 'no'} modules: list of "
                          f"{DOMAINS_DIR}/<d>/{WIRING_FILE}; it belongs to exactly one domain (HOM-2008)")
    for d, mods in children.items():
        p = f"{DOMAINS_DIR}/{d}/{WIRING_FILE}"
        if mods and d not in domains:
            errors.append(f"{p}: domain {d} has modules but no card {DOMAINS_DIR}/{d}/card.md")
        errors += [f"{p}: modules: names {m}, which has no {BUNDLE}/modules/{m}/card.md"
                   for m in mods if m not in modules]
        if not os.path.isfile(os.path.join(root, p)):
            continue
        for k, v in _pairs(_load_yaml(root, p, [])):  # a parse error is already reported
            for m in (v if isinstance(v, list) else [v]) if k in WIRING_KEYS else []:
                if str(m) not in mods:
                    errors.append(f"{p}: {k} names module {m}, which is not in modules: of domain {d}")
    return errors


def inbound_links(cards, root=ROOT):
    """{card id: set of card ids linking to it}, from card bodies only; indexes and
    cross-cutting entry points (quickstart) do not count."""
    inbound = {cid: set() for cid in cards}
    for cid, (fm, _, _) in cards.items():
        if (fm or {}).get("domain") == CROSS_CUTTING:
            continue
        where = card_file(cid)
        with open(os.path.join(root, where), encoding="utf-8") as f:
            _, body, _ = split_frontmatter(f.read())
        for target in LINK.findall(re.sub(r"`[^`]*`", "", body)):
            if ref_mod.is_ref(target):
                path = ref_mod.resolve_ref(where, target, root)[0]
                other = card_id(path) if path else None
            elif SCHEME.match(target) or target.startswith("#"):
                continue
            else:
                other = card_id(resolve(where, target))
            if other in inbound and other != cid:
                inbound[other].add(cid)
    return inbound


def orphans(cards, root=ROOT):
    """Warnings for cards no other card links to (index.md does not count; HOM-451). Entry
    points (domain cross-cutting) and deprecated cards are exempt."""
    inbound = inbound_links(cards, root)
    return [f"{card_file(cid)}: orphan, no other card links to it (add a link from a related card)"
            for cid, (fm, _, _) in sorted(cards.items())
            if fm and not inbound[cid] and fm.get("domain") != CROSS_CUTTING
            and fm.get("status") != "deprecated"]


def trust_tiers(cards):
    """Counts like vault-lint trust_tier_counts: verified (a verified event with at >=
    generated.at, OKF v0.3), unverified, deprecated."""
    counts = {"verified": 0, "unverified": 0, "deprecated": 0}
    for fm, _, _ in cards.values():
        if not fm:
            continue
        if fm.get("status") == "deprecated":
            counts["deprecated"] += 1
            continue
        gen = parse_instant(str((fm.get("generated") or {}).get("at") or "")) \
            if isinstance(fm.get("generated"), dict) else None
        ver = fm.get("verified") or []
        ats = [parse_instant(str(e.get("at"))) for e in (ver if isinstance(ver, list) else [ver])
               if isinstance(e, dict) and e.get("at")]
        ok = gen and any(a and a >= gen for a in ats)
        counts["verified" if ok else "unverified"] += 1
    return counts


def code_patterns(cid, fm, root=ROOT):
    """A card's code_refs as repo path patterns; @/ and okf: entries resolved (HOM-871)."""
    refs = fm.get("code_refs") if fm and isinstance(fm.get("code_refs"), list) else []
    return [ref_mod.resolve_ref(card_file(cid), str(r), root)[0] if ref_mod.is_ref(str(r)) else r
            for r in refs]


def owners(path, cards, root=ROOT):
    return [cid for cid, (fm, _, _) in cards.items()
            if any(p and matches(path, p) for p in code_patterns(cid, fm, root))]


def drift(changed, cards, waived, root=ROOT):
    """Errors for changed files whose card did not change. Returns (errors, touched card ids)."""
    errors, touched = [], set()
    changed_cards = {card_id(p) for p in changed} & set(cards)
    touched |= changed_cards
    stale = {}
    for path in changed:
        for cid in owners(path, cards, root):
            touched.add(cid)
            if cid in changed_cards or cid in waived or "all" in waived:
                continue
            stale.setdefault(cid, []).append(path)
    for cid, paths in sorted(stale.items()):
        errors.append(f"{card_file(cid)} not updated, but its code_refs changed: "
                      f"{', '.join(paths[:5])}{' ...' if len(paths) > 5 else ''} "
                      f"(update the card, or add 'OKF-unchanged: {cid}' to a commit message)")
    return errors, touched


def staleness(cards, touched, now):
    errors, warnings = [], []
    for cid, (fm, _, _) in cards.items():
        t = parse_instant(fm.get("stale_after") or "") if fm and fm.get("status") != "deprecated" else None
        if not t:
            continue
        msg = f"{card_file(cid)}: stale_after {fm['stale_after']}"
        if now >= t:
            (errors if cid in touched else warnings).append(
                msg + " has passed: check the card against the code, then move stale_after ahead")
        elif t - now <= dt.timedelta(days=WARN_DAYS):
            warnings.append(msg + f" is within {WARN_DAYS} days")
    return errors, warnings


def merge_base(base):
    return git("merge-base", base, "HEAD").strip()


def commit_time(rev):
    return dt.datetime.fromtimestamp(int(git("log", "-1", "--format=%ct", rev).strip()), dt.timezone.utc)


def changed_since(base):
    mb = merge_base(base)
    changed = [p for p in git("diff", "--name-only", mb).splitlines() if p]
    changed += [p for p in git("ls-files", "--others", "--exclude-standard").splitlines() if p]
    msgs = git("log", "--format=%B", f"{mb}..HEAD")
    waived = set()
    for m in WAIVER.findall(msgs):
        waived |= {x.strip() for x in m.split(",") if x.strip()}
    return sorted(set(changed)), waived


def pr_changed(changed):
    """The changed paths the per-change rules see: none for Renovate (it never edits cards)."""
    return [] if os.environ.get("PR_AUTHOR") == "renovate[bot]" else changed


def _without_verified(text):
    """Frontmatter minus `verified`, plus the body: what a card says apart from verification."""
    _, body, _ = split_frontmatter(text)
    fm, err = parse_card(text)
    if err or fm is None:
        return text
    return {k: v for k, v in fm.items() if k != "verified"}, body


def _generated_at(text):
    fm, err = parse_card(text)
    gen = fm.get("generated") if fm and not err else None
    return parse_instant(str(gen.get("at") or "")) if isinstance(gen, dict) else None


# Clock skew allowed between the writer of generated.at and the check (HOM-1608).
FUTURE_TOLERANCE = dt.timedelta(minutes=5)


def date_bump(changed, cards, base_text, head_text, now, base_time):
    """HOM-732: a card changed against the merge base, and present there, needs a strictly newer
    generated.at. A change of only `verified` and a new card pass. HOM-1608: a changed or new
    card's generated.at may not be later than now + FUTURE_TOLERANCE, and a base value later than
    base_time (the merge base's commit time) + FUTURE_TOLERANCE was already bogus, so it demands no
    newer value; base_time, not now, keeps a re-run hours later stable. base_text/head_text: path ->
    text or None. Errors name the card file only (they go into the trusted review header)."""
    errors = []
    for path in changed:
        cid = card_id(path)
        if cid not in cards or card_file(cid) != path:
            continue
        base, head = base_text(path), head_text(path)
        if head is None or (base is not None and _without_verified(base) == _without_verified(head)):
            continue
        new = _generated_at(head)
        if new and new > now + FUTURE_TOLERANCE:
            errors.append(f"{path}: generated.at {new.strftime('%Y-%m-%dT%H:%M:%SZ')} is in the future "
                          f"(now {now.strftime('%Y-%m-%dT%H:%M:%SZ')}): use UTC, "
                          "date -u +%Y-%m-%dT%H:%M:%SZ")
            continue
        old = _generated_at(base) if base is not None else None
        if old and old > base_time + FUTURE_TOLERANCE:
            continue
        if old and (new is None or new <= old):
            errors.append(f"{path} changed, but generated.at is not newer than on the merge base "
                          f"({old.strftime('%Y-%m-%dT%H:%M:%SZ')}): set it to the time of the change")
    return errors


def git_text(rev, path):
    """Text of path at rev, or None when it does not exist there."""
    r = subprocess.run(["git", "-C", ROOT, "show", f"{rev}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def file_text(path):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def claim_check(cards, changed, root=ROOT, repo=None):
    """Claims with code evidence (HOM-455, .ai/platform/engine/okf/kod/claims.py). Returns (errors, warnings).
    A footnote without a claim (or the reverse) or a bad resource always fails. A claim that is
    not ok (changed, moved, missing) fails when the change touches its card or its evidence
    file; otherwise (and for Renovate, whose changed list is empty) it only warns."""
    errors, warnings = [], []
    paths = [card_file(cid) for cid in sorted(cards)]
    paths = [p for p in paths if os.path.isfile(os.path.join(root, p))]
    results, errors = claims_mod.check(paths, root, repo)
    touched = set(changed)
    for r in results:
        if r["state"] == "ok":
            continue
        hit = r["card"] in touched or r["path"] in touched
        (errors if hit else warnings).append("claim " + claims_mod.describe(r))
    return errors, warnings


def scorecard(binary=None):
    """Advisory lines from `okf validate .ai --scorecard` (okf-agent-memory, HOM-452), never
    errors. Empty when the pinned binary is missing (GitHub CI) or OKF_SCORECARD=0. The tool
    reads OKF v0.3 since v0.9.0 (HOM-508: `okf validate .ai` is clean); the grade is a trend."""
    binary = binary or os.environ.get("OKF_BIN") or os.path.expanduser("~/.local/bin/okf")
    if os.environ.get("OKF_SCORECARD") == "0" or not os.access(binary, os.X_OK):
        return []
    try:
        r = subprocess.run([binary, "validate", os.path.join(ROOT, BUNDLE), "--scorecard"],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return [f"okf scorecard skipped: {e}"]
    lines = [ln.strip() for ln in (r.stdout + r.stderr).splitlines()]
    keep = [ln for ln in lines if ln.startswith(("OKF v", "Quality Scorecard", "•", "-", "warn", "error"))]
    return ["okf scorecard (advisory): " + ln for ln in keep]


def index_generated(root=ROOT):
    """Errors unless .ai/okf/index.md equals the output of .ai/platform/engine/okf/kod/indeks.py (HOM-1113)."""
    sys.path.insert(0, OKF_PATH)
    import indeks  # lazy: indeks imports this module
    try:
        want = indeks.generate(root)
    except ValueError as e:
        return str(e).split("\n")
    have = ""
    path = os.path.join(root, indeks.INDEX)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            have = f.read()
    return [] if have == want else [f"{indeks.INDEX} differs from the cards {indeks.FIX}"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=os.environ.get("HOMELAB_BASE") or "main")
    args = ap.parse_args()
    cards = load_cards()
    tracked = git("ls-files").splitlines()
    errors = (validate(cards, index_links(), tracked) + validate_bundle(tracked) + validate_services()
              + validate_domains(cards) + validate_tiers() + index_generated())
    leaf_err, leaf_warn, sizes = leaf_sizes()
    errors += leaf_err + leaf_format_errors(leaf_format(), leaf_known())
    changed, waived = changed_since(args.base)
    changed = pr_changed(changed)
    mb = merge_base(args.base)
    d_err, touched = drift(changed, cards, waived)
    now = dt.datetime.now(dt.timezone.utc)
    d_err += date_bump(changed, cards, lambda p: git_text(mb, p), file_text, now, commit_time(mb))
    s_err, warnings = staleness(cards, touched, now)
    c_err, c_warn = claim_check(cards, changed, repo=claims_mod.repo_url())
    errors += d_err + s_err + c_err
    warnings += c_warn + leaf_warn
    warnings += orphans(cards)
    warnings += scorecard()
    for w in warnings:
        print("WARN " + w)
    for e in errors:
        print("FAIL " + e)
    print("module start context, est_tokens: " + ", ".join(
        f"{m} {t}" for m, (_, t) in sorted(sizes.items(), key=lambda x: -x[1][1])))
    if errors:
        return 1
    print(f"OK   {len(cards)} OKF cards valid ({len(agent_homes())} agents); "
          f"{len(touched)} touched by this change; trust tiers "
          + ", ".join(f"{k} {v}" for k, v in trust_tiers(cards).items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
