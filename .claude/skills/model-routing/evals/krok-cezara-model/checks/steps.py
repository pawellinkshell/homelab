"""Agent steps of .ai/cezar/workflows/dysk.yaml from the run diff: [(id, text of the step)]."""
import re
import ocena as o

PATH = ".ai/cezar/workflows/dysk.yaml"


def steps():
    diff, lines, on = o.read("diff.patch"), [], False
    for l in diff.splitlines():
        if l.startswith("+++ "):
            on = l == "+++ b/" + PATH
        elif on and l.startswith("+") and not l.startswith("+++"):
            lines.append(l[1:])
    text = "\n".join(lines)
    if not text:
        return None
    parts = re.split(r"(?m)^\s*-\s+id:\s*", text)[1:]
    return [(p.split("\n", 1)[0].strip(), p) for p in parts if re.search(r"(?m)^\s+prompt:", p)]


def model(step):
    """The step's own `model:` value (a key beside `prompt:`, not a line inside the prompt)."""
    indent = re.search(r"(?m)^([ \t]+)prompt:", step).group(1)
    m = re.search(rf"(?m)^{indent}model:[ \t]*[\"']?([\w.\[\]-]+)", step)
    return m.group(1) if m else None
