#!/usr/bin/env python3
"""Module isolation guard (HOM-1987, epic HOM-1984): a module never reaches into another module.

Modules are the folders of `.ai/modules/`. Rules (the word in brackets starts a list entry):
- [path] code of a module, `.ai/infra/` or the smoke service names another module's repo folder (also
  split: `"..", "paperless", "kod"`, `parents[2] / "paperless"`) or its folder on the host (`/opt/<module>`, `state.owns`),
- [mount], [env_file], [file] compose takes a file from another module's folder or from a parent of it,
- [network], [volume] compose joins an external network, another container's network or an external volume,
- [docker.sock] compose mounts the Docker socket,
- [address], [token] a module holds another module's address or the name of its secret variable,
- [name] `.ai/infra/`, `homepage`, `metryki` or smoke names a concrete module,
- [host_op] `host_ops` of a module.yaml asks for a command that pve-op or `policy.toml` does not know.
Never allowed, not even through the list: `/opt/pub` outside the module's own subfolder (only
`metryki-stan` may read the whole), `metryki-rozmiary` without `network_mode: none`, with `extends`,
`volumes_from` or a writable mount outside its own folder, two modules owning one folder, a compose file that cannot be read.

Today's violations are in `isolation_known.json` (`{file: {rule: [target]}}`). A violation outside the
list fails, and so does an entry that no longer occurs: remove it with the fix. The list only shrinks;
it is class C like this file. Messages show a variable name or host:port, never a value (A6).

The generated block of metryki's `stan.py` lists every publishing module, so [name] skips it, but only while
it equals what `published.py` makes of the module.yaml files. A block that differs is an error no list entry
can waive (HOM-1996). The other rules read the block too.

Tests are read only for [path]; smoke tests are not read, their fixtures are made of module paths.
A folder that no module.yaml lists in `state.owns` belongs to nobody (`/mnt/crucial/media`,
`/mnt/crucial/zrzuty-stan`), so mounting it is not reported.

shortcut: tailnet names (`*.ts.net`) are not mapped to modules, add them when module.yaml holds them;
compose files of platform services (vaultwarden, bramka) are not checked, only modules are;
a module name or a parent folder that code keeps in a variable or builds at run time is not followed
(`MODS / "paperless" / "x.py"`; with `"kod"` after the name it is found). `.parent / "paperless"` counts
as the other module even where it is the module's own subfolder of that name.

Run: python3 .ai/platform/engine/checks/kod/check_isolation.py (from anywhere).
"""
import ast
import json
import posixpath
import re
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / ".ai").is_dir())
sys.path.insert(0, str(HERE.parents[1] / "okf" / "kod"))
import miniyaml  # noqa: E402

sys.path.append(str(ROOT / ".ai" / "modules" / "metryki" / "kod"))
import published  # noqa: E402

KNOWN = ".ai/platform/engine/checks/kod/isolation_known.json"
MODULES = ".ai/modules/"
SMOKE = ".ai/platform/services/smoke/kod/"
POLICY = ".ai/platform/services/pve-op/kod/policy.toml"
PVE_OP = ".ai/platform/services/pve-op/kod/pve-op"
NAME_MODULES = ("homepage", "metryki")      # modules that must not name the others
STAN = MODULES + "metryki/kod/stan.py"       # holds the generated block of published.py
GENERATED = (SMOKE + "moduly.json", ".ai/infra/compute/docker/kod/moduly.json")  # module_contracts.py checks both
SKIP_EXT = (".md", ".svg", ".png", ".jpg", ".ico", ".woff2", ".pdf", ".lock")
CT_IP = {"101": "192.168.51.12", "109": "192.168.51.26", "110": "192.168.51.27"}
HA_IP = "192.168.51.11"                      # Home Assistant: a VM, no compose file
TOKEN_ALIAS = {"HA": {"homeassistant"}, "WUD": {"metryki", "wud-krytyczne"}}
SECRET = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|(?:^|_)(?:KEY|PASS|HASLO)(?:_|$)")
SEP = r"""(?:/|["']\s*[,/]\s*["'])"""        # "/" or the gap in os.path.join("a", "b") and Path / "b"
HOST_PATH = re.compile(r"(?<![\w.\-/}])/(?:opt|mnt/crucial|var/lib/docker/volumes)/[\w.\-/]*")
HOST_SPLIT = re.compile(r"""(?<![\w.\-/}])(/opt|/mnt/crucial)/?["']\)*\s*[,/+]\s*["'](\w[\w.\-/]*)""")
# a folder above the file: `.parent / "`, `.parents[2] / "`, `.parent.joinpath("`, `dirname(x), "`
ABOVE = r"""(?:\.parent|\.parents\[[^\]\n]+\]|dirname\([^\n]*?\))\)*\s*(?:[/,]|\.joinpath\()\s*["']"""
ADDRESS = re.compile(r"(?<![\w.])(192\.168\.51\.\d+|lab\.home)(?::(\d+))?(?![\w.]*\d)")
PUB = "/opt/pub"


def inside(path, parent):
    return path == parent or path.startswith(parent.rstrip("/") + "/")


def line_at(text, pos):
    return text.count("\n", 0, pos) + 1


def is_test(rel):
    name = posixpath.basename(rel)
    return name.startswith("test_") or "/tests/" in rel


class Guard:
    def __init__(self, root, files):
        self.root, self.files = Path(root), sorted(files)
        self.found = {}      # (file, rule, target) -> line of the first occurrence
        self.hard = []       # messages no list entry can waive
        self.modules = sorted({f.split("/")[2] for f in self.files
                               if f.startswith(MODULES) and f.count("/") > 2})
        alt = "|".join(re.escape(m) for m in sorted(self.modules, key=len, reverse=True)) or r"(?!)"
        self.name_re = re.compile(r"(?<![^\W_])(%s)(?![^\W_])" % alt)
        # `<module>/kod` counts after any prefix, a bare `<module>` only after a parent folder
        by_kod = r"(?<!/opt/)(?<![\w-])(?=(?:%s)(?:%s|\.)kod(?![\w-]))" % (alt, SEP)
        self.repo_re = re.compile(
            r"""(?:(?:modules|\.\.)%s|%s|%s)(%s)(?![\w-])((?:/[\w.\-]+)+|(?:["']\s*[,/]\s*["'][\w.\-/]+)*)"""
            % (SEP, ABOVE, by_kod, alt))
        self.owns = {m: ["/opt/" + m] for m in self.modules}
        self.meta = {}
        self.ports = {}      # (ip, port) -> module

    def text(self, rel):
        try:
            return (self.root / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):    # binary, or deleted in the working tree
            return ""

    def yaml(self, rel):
        try:
            data = miniyaml.loads(self.text(rel))
        except Exception:    # the reader's message quotes the raw value, so it is not repeated
            data = None
        if not isinstance(data, dict):
            self.hard.append("%s:1: not readable as YAML, so its isolation cannot be checked" % rel)
            return {}
        return data

    def add(self, rel, line, rule, target):
        self.found.setdefault((rel, rule, target), line)

    def others(self, path, module, parents=False):
        """Modules other than `module` that own `path` (or, with parents, something below it)."""
        return [m for m, own in self.owns.items() if m != module
                and any(inside(path, o) or (parents and inside(o, path)) for o in own)]

    # --- facts about all modules ---

    def load(self):
        for m in self.modules:
            rel = MODULES + m + "/module.yaml"
            if rel in self.files:
                self.meta[m] = self.yaml(rel)
                state = self.meta[m].get("state") or {}
                self.owns[m] += [p.rstrip("/") for p in state.get("owns") or []]
        for m in self.modules:
            for p in sorted(set(self.owns[m])):
                for other in self.others(p, m):
                    self.hard.append("%s%s/module.yaml:%d: state.owns %s belongs to module %s" % (
                        MODULES, m, self.find_line(MODULES + m + "/module.yaml", p), p, other))
        self.composes = {}
        for f in self.files:
            if f.startswith(MODULES) and "/kod/" in f and f.endswith((".yml", ".yaml")) and (
                    "compose" in posixpath.basename(f) or re.search(r"^services:\s*(#.*)?$", self.text(f), re.M)):
                self.composes[f] = self.yaml(f)
        for f, doc in self.composes.items():
            m = f.split("/")[2]
            ct = re.search(r'"ct":\s*"(\d+)"', self.text(MODULES + m + "/kod/manifest.json"))
            for svc in self.services(doc).values():
                for p in svc.get("ports") or []:
                    if isinstance(p, dict):
                        ip, port = p.get("host_ip"), str(p.get("published"))
                    else:
                        parts = str(p).split("/")[0].split(":")
                        if len(parts) < 2:
                            continue
                        ip, port = (parts[0] if len(parts) == 3 else None), parts[-2]
                    if ip in (None, "0.0.0.0"):
                        ip = CT_IP.get(ct.group(1) if ct else "101")
                    self.ports[(ip, port)] = m

    @staticmethod
    def services(doc):
        return {n: s for n, s in (doc.get("services") or {}).items() if isinstance(s, dict)}

    def find_line(self, rel, needle, service=None):
        """Line of `needle`, searched from the service's header first, then in the whole file."""
        lines = self.text(rel).split("\n")
        start = next((i for i, x in enumerate(lines) if service and re.match(
            r"\s+[\"']?%s[\"']?:\s*(#.*)?$" % re.escape(service), x)), 0)
        whole = re.compile(r"(?<![\w./-])%s(?![\w./-])" % re.escape(needle))   # "/opt" is not "/opt/x"
        for i in [*range(start, len(lines)), *range(start)]:
            if whole.search(lines[i]) and not lines[i].lstrip().startswith("#"):
                return i + 1
        return start + 1

    # --- compose ---

    def expand(self, value, module):
        """`${VAR}` and `${VAR:-default}` with the module's .env.example as the source of values."""
        env = dict(re.findall(r"^([A-Za-z_]\w*)=(\S*)", self.text(MODULES + module + "/kod/.env.example"), re.M))
        return re.sub(r"\$\{(\w+)(?::?-([^}]*))?[^}]*\}|\$(\w+)",
                      lambda m: env.get(m.group(1) or m.group(3)) or m.group(2) or m.group(0), value)

    def resolve(self, raw, module):
        """Normal absolute host path of a compose source; relative ones start in /opt/<module>."""
        raw = re.sub(r"^~(?=/|$)", "/root", self.expand(str(raw), module))
        return "/" + posixpath.normpath(posixpath.join("/opt/" + module, raw)).lstrip("/")

    def source(self, rel, svc, rule, raw, mode=""):
        """One file or folder of the host that a compose file uses."""
        module = rel.split("/")[2]
        raw = str(raw)
        path = self.resolve(raw, module)
        line = self.find_line(rel, raw, svc)
        shown = path + (":" + mode if mode else "")
        if path.endswith("/docker.sock"):
            return self.add(rel, line, "docker.sock", "%s %s" % (svc, shown))
        if inside(path, PUB):
            whole_read = (module, svc, path, mode) == ("metryki", "metryki-stan", PUB, "ro")
            if not whole_read and not inside(path, PUB + "/" + module):
                self.hard.append("%s:%d: %s uses %s; a module gets only %s/%s" % (rel, line, svc, shown, PUB, module))
            return None
        if rule == "mount" and (module, svc) == ("metryki", "metryki-rozmiary") and path in ("/opt", "/mnt/crucial"):
            return None      # allowed, and checked by sizes_reader()
        escapes = not raw.startswith(("/", "~", "$")) and not inside(path, "/opt/" + module)
        if "$" in path or escapes or self.others(path, module, parents=True):
            self.add(rel, line, rule, "%s %s" % (svc, shown))
        return None

    @staticmethod
    def volume(v):
        """(host source or None, mode) of a short or long volume entry."""
        if isinstance(v, dict):
            return (v.get("source") if v.get("type") == "bind" else None), "ro" if v.get("read_only") else "rw"
        v = re.sub(r"\$\{[^}]*\}", lambda m: m.group(0).replace(":", "\0"), str(v))
        parts = [p.replace("\0", ":") for p in v.split(":")]
        src = parts[0] if len(parts) > 1 and parts[0][:1] in "/.~$" else None
        return src, "ro" if len(parts) > 2 and "ro" in parts[2].split(",") else "rw"

    def compose(self, rel, doc):
        as_list = lambda x: x if isinstance(x, list) else [] if x is None else [x]  # noqa: E731
        for name, svc in self.services(doc).items():
            for v in svc.get("volumes") or []:
                src, mode = self.volume(v)
                if src:
                    self.source(rel, name, "mount", src, mode)
            for e in as_list(svc.get("env_file")):
                self.source(rel, name, "env_file", e.get("path") if isinstance(e, dict) else e)
            build, ext = svc.get("build"), svc.get("extends")
            build = build if isinstance(build, dict) else {"context": build}
            context = str(build.get("context") or ".")
            more = build.get("additional_contexts") or {}
            more = list(more.values()) if isinstance(more, dict) else [str(x).partition("=")[2] for x in more]
            files = [build.get("context"), ext.get("file") if isinstance(ext, dict) else None, *more]
            if build.get("dockerfile") and "://" not in context:     # relative to the context
                files.append(posixpath.join(context, str(build["dockerfile"])))
            for p in files:
                if p and not re.match(r"[a-z-]+:", str(p)):      # not https://, docker-image://, service:
                    self.source(rel, name, "file", p)
            joined = [str(svc.get("network_mode") or "")] + [str(x) for x in svc.get("volumes_from") or []]
            for j in joined:
                if j.startswith("container:"):
                    self.add(rel, self.find_line(rel, j, name), "network", "%s %s" % (name, j))
        for inc in as_list(doc.get("include")):
            for p in as_list(inc.get("path") if isinstance(inc, dict) else inc):
                self.source(rel, "include", "file", p)
            for p in as_list(inc.get("env_file") if isinstance(inc, dict) else None):
                self.source(rel, "include", "env_file", p)
        for kind in ("secrets", "configs"):
            for name, d in (doc.get(kind) or {}).items():
                if isinstance(d, dict) and d.get("file"):
                    self.source(rel, name, "file", d["file"])
        for kind, rule in (("networks", "network"), ("volumes", "volume")):
            for name, d in (doc.get(kind) or {}).items():
                if not isinstance(d, dict):
                    continue
                if d.get("external"):
                    shown = d.get("name") or name
                    self.add(rel, self.find_line(rel, "external", name), rule, "external %s" % shown)
                device = (d.get("driver_opts") or {}).get("device")
                if device:
                    self.source(rel, name, "mount", device, "rw")

    def sizes_reader(self, rel, doc):
        """metryki-rozmiary sees every stack's files, .env included: no network and read-only, always."""
        svc = self.services(doc).get("metryki-rozmiary")
        if rel.split("/")[2] != "metryki" or svc is None:
            return
        line = self.find_line(rel, "metryki-rozmiary:")
        if svc.get("network_mode") != "none" or svc.get("networks"):
            self.hard.append("%s:%d: metryki-rozmiary must have `network_mode: none`" % (rel, line))
        for key in ("extends", "volumes_from"):
            if svc.get(key):
                self.hard.append("%s:%d: metryki-rozmiary must not use %s, it hides mounts" % (rel, line, key))
        for v in svc.get("volumes") or []:
            src, mode = self.volume(v)
            if not src:      # a named volume may be a host folder too
                name = v.get("source") if isinstance(v, dict) else str(v).split(":")[0]
                src = (((doc.get("volumes") or {}).get(name) or {}).get("driver_opts") or {}).get("device")
            path = self.resolve(src, "metryki") if src else ""
            if src and mode != "ro" and ("$" in path or not inside(path, "/opt/metryki")):
                self.hard.append("%s:%d: metryki-rozmiary must mount %s with :ro" % (
                    rel, self.find_line(rel, src, "metryki-rozmiary"), path))

    # --- text ---

    def code(self, rel, module, own, names):
        """Paths, addresses and secret names in one file; own = the unit's name, names = report names."""
        text = self.text(rel)
        rest = list(text)
        test, compose = is_test(rel), rel in self.composes

        def hit(m, rule, target):
            self.add(rel, line_at(text, m.start()), rule, target)
            rest[m.start():m.end()] = [c if c == "\n" else " " for c in m.group(0)]

        for m in self.repo_re.finditer(text):
            if m.group(1) != own and not (compose and m.group(0).startswith("..")):   # compose() has it
                tail = re.sub(SEP, "/", m.group(2)).rstrip(".")
                hit(m, "path", MODULES + m.group(1) + tail)
        if test:
            return
        if not compose:      # compose() reads the mounts with their mode
            for m in HOST_PATH.finditer(text):
                path = m.group(0).rstrip("/.")
                if self.others(path, own):
                    hit(m, "path", path)
            for m in HOST_SPLIT.finditer(text):
                path = "/".join(m.groups()).rstrip("/.")
                if self.others(path, own):
                    hit(m, "path", path)
        if module:
            self.addresses(rel, text, module)
            self.tokens(rel, text, module, compose)
        if names:
            if rel == STAN and self.block_is_generated(text):
                start, end = text.index(published.BEGIN), text.index(published.END)
                rest[start:end] = [c if c == "\n" else " " for c in text[start:end]]
            for n, line in enumerate("".join(rest).split("\n"), 1):
                if not line.lstrip().startswith(("#", "//")):
                    for m in self.name_re.finditer(line):
                        if m.group(1) != own:
                            self.add(rel, n, "name", m.group(1))

    def block_is_generated(self, text):
        """True when the published block of stan.py equals the generator's output, else a hard error."""
        try:
            want, errors = published.expected(str(self.root))
            if not errors and published.with_block(text, want) == text:
                return True
            why = "; ".join(errors) or "the block differs from module.yaml, run published.py --write"
        except Exception as e:   # a broken module.yaml or marker: the block cannot be trusted
            why = "cannot compare the block (%s: %s)" % (type(e).__name__, e)
        self.hard.append("%s:%d: published block: %s" % (STAN, line_at(text, max(text.find(published.BEGIN), 0)), why))
        return False

    def addresses(self, rel, text, module):
        for m in ADDRESS.finditer(text):
            if text[text.rfind("\n", 0, m.start()) + 1:m.start()].lstrip().startswith("#"):
                continue
            host, port = m.groups()
            if host == HA_IP or (host, port) == ("lab.home", "8123"):
                owners = {"homeassistant"}
            elif host == "lab.home":     # Caddy in CT 107 serves each app on the app's own port
                owners = {mod for (_, p), mod in self.ports.items() if p == port}
            else:
                owners = {self.ports.get((host, port))} - {None}
            if owners and module not in owners:
                self.add(rel, line_at(text, m.start()), "address", host + (":" + port if port else ""))

    def tokens(self, rel, text, module, compose):
        if ".env" in posixpath.basename(rel):
            names = re.finditer(r"^[ \t]*#?[ \t]*(?:export )?([A-Z][A-Z0-9_]*)=", text, re.M)
        elif compose:
            names = re.finditer(r"""(?:^[ \t]*(?:-[ \t]*)?["']?|\$\{?)([A-Z][A-Z0-9_]*)(?=["']?\s*[=:?}\-])""", text, re.M)
        else:
            names = re.finditer(r"""(?:["']|\$\{?|\{\{)([A-Z][A-Z0-9_]*)(?=["':}\-])""", text)
        for m in names:
            var = m.group(1)
            if not SECRET.search(var):
                continue
            as_var = lambda name: "_%s_" % name.upper().replace("-", "_")  # noqa: E731
            padded = as_var(var).replace(as_var(module), "_")    # IMMICH_POWER_TOOLS_KEY is not immich's
            for mod in self.modules:
                if mod != module and as_var(mod) in padded:
                    self.add(rel, line_at(text, m.start(1)), "token", var)
            for alias, mods in TOKEN_ALIAS.items():
                if "_%s_" % alias in padded and module not in mods:
                    self.add(rel, line_at(text, m.start(1)), "token", var)

    # --- host_ops against pve-op ---

    def host_ops(self):
        wanted = {m: d["host_ops"] for m, d in self.meta.items() if isinstance(d.get("host_ops"), dict)}
        if not wanted:
            return
        policy = tomllib.loads(self.text(POLICY))
        lanes = next(n.value for n in ast.parse(self.text(PVE_OP)).body if isinstance(n, ast.Assign)
                     and getattr(n.targets[0], "id", "") == "LANES")
        known = set(ast.literal_eval(lanes))
        for m, ops in wanted.items():
            rel, target = MODULES + m + "/module.yaml", str(ops.get("target"))
            for key in ("read", "write", "owner_consent"):
                for op in ops.get(key) or []:
                    if op not in known or not self.granted(policy, m, target.removeprefix("ct"), op):
                        self.add(rel, self.find_line(rel, op, "host_ops"), "host_op", "%s %s" % (target, op))

    @staticmethod
    def granted(policy, module, target, op):
        """Does policy.toml list what the op needs? Sections it does not know are ignored."""
        guest = (policy.get("targets") or {}).get(target)
        apps = policy.get("apps") or {}
        if guest is None:
            return False
        if op in ("app-deploy", "app-diff", "app-rollback"):
            return module in apps.get("stacks", []) and target in apps.get("cts", [])
        if op == "mkdir-app":
            return target in apps.get("cts", [])
        if op in ("deploy", "deploy-diff", "deploy-rollback"):
            return module in (policy.get("deploy") or {}).get("components", [])
        units = {"run-unit": ["run_units"], "restart": ["restart_units"],
                 "status": ["read_units", "run_units", "restart_units"],
                 "logs": ["read_units", "run_units", "restart_units"]}
        if op in units:
            return any(guest.get(k) for k in units[op])
        if op in ("snapshot", "apt-upgrade"):
            return bool(guest.get(op.replace("-", "_")))
        section = {"asus-poweroff": ("asus", "poweroff"), "ha-zdania": ("ha_zdania", "allowed"),
                   "self-update": ("self_update", "allowed"), "self-update-diff": ("self_update", "allowed")}
        if op in section:
            return bool((policy.get(section[op][0]) or {}).get(section[op][1]))
        return True

    def run(self):
        self.load()
        for rel, doc in self.composes.items():
            self.compose(rel, doc)
            self.sizes_reader(rel, doc)
        for rel in self.files:
            if rel.endswith(SKIP_EXT) or rel.startswith(GENERATED) or "/kod/" not in rel:
                continue
            if rel.startswith(MODULES):
                m = rel.split("/")[2]
                self.code(rel, m, m, m in NAME_MODULES)
            elif rel.startswith(".ai/infra/") or (rel.startswith(SMOKE) and not is_test(rel)):
                self.code(rel, None, rel.split("/kod/")[0].rsplit("/", 1)[1], True)
        self.host_ops()
        return self


def compare(guard, known):
    """Messages: hard errors, violations outside the list, list entries that no longer occur."""
    listed = {(f, rule, t) for f, rules in known.items() for rule, ts in rules.items() for t in ts}
    errs = list(guard.hard)
    for key in sorted(set(guard.found) - listed):
        errs.append("%s:%d: [%s] %s reaches outside its module" % (key[0], guard.found[key], key[1], key[2]))
    for key in sorted(listed - set(guard.found)):
        errs.append("%s:1: [%s] %s no longer occurs in %s; remove the entry" % (KNOWN, key[1], key[2], key[0]))
    return errs


def main(root=ROOT):
    r = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard", "--", ".ai"],
                       cwd=root, capture_output=True, text=True, encoding="utf-8", check=False)
    files = [f for f in r.stdout.split("\0") if f]
    if r.returncode or not files:
        print("FAIL git ls-files: " + (r.stderr.strip() or "no files"))
        return 2
    known = json.loads((Path(root) / KNOWN).read_text(encoding="utf-8"))["known"]
    guard = Guard(root, files).run()
    errs = compare(guard, known)
    for e in errs:
        print("FAIL " + e)
    print("module isolation: %s (%d known violations left)" % (
        "FAIL" if errs else "OK", sum(len(t) for rules in known.values() for t in rules.values())))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
