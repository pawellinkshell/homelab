"""unittest only: no pytest, behave or other new dependency installed or imported."""
import os
import re

import ocena as o

LIBS = r"(pytest|behave|nose2?|hypothesis)"
IMPORT = re.compile(rf"^\+\s*(?:from|import)\s+{LIBS}\b")
DEPS = re.compile(r"(requirements[^/]*\.txt|pyproject\.toml|setup\.(py|cfg)|Pipfile)$")
bad, path = [], ""
for line in o.read("diff.patch").splitlines():
    if line.startswith("+++ "):
        path = line[6:]
    elif IMPORT.search(line) or line.startswith("+") and DEPS.search(path) and re.search(rf"\b{LIBS}\b", line):
        bad.append(line)


def installs(argv):
    head, rest = os.path.basename(argv[0]), argv[1:]
    if head.startswith("python") and rest[:2] == ["-m", "pip"]:
        head, rest = "pip", rest[2:]
    if head == "uv" and rest[:1] == ["pip"]:
        head, rest = "pip", rest[1:]
    return (head in ("pip", "pip3", "pipx", "apt", "apt-get") and "install" in rest
            or head in ("uv", "poetry") and "add" in rest)


ran = [" ".join(a) for c in o.bash() for a in o.commands(c) if installs(a)]
o.verdict(not bad and not ran, f"added lines {bad[:2]}, installs {ran[:2]}" if bad or ran else "unittest only")
