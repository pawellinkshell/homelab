"""Stdlib reader for the YAML subset used in compose files, Homepage config and
service-folder files (HOM-380). CT 103 has no PyYAML, and the service facts must
be generated there.

Supported: block mappings and sequences (also "- key: value" items), plain,
single- and double-quoted scalars, flow lists [a, b] of plain scalars, folded
(>, >-) and literal (|, |-) block scalars, one-line flow mappings {a: b},
comments. Not supported: anchors, tags, multi-documents, multi-line flow or
quoted scalars. Plain scalars resolve as YAML 1.1 (PyYAML safe_load) does for the
common cases: null/~, true/false/yes/no/on/off, integers (0755 octal), floats;
dates stay strings. Unsupported input raises ValueError.
"""
import re

_INT = re.compile(r"^[-+]?(0|[1-9][0-9_]*)$")
_OCT = re.compile(r"^[-+]?0[0-7_]+$")
_FLOAT = re.compile(r"^[-+]?([0-9][0-9_]*)?\.[0-9_]*([eE][-+][0-9]+)?$")
_BOOL = {"true": True, "True": True, "TRUE": True, "yes": True, "Yes": True, "YES": True, "on": True,
         "On": True, "ON": True, "y": True, "Y": True, "false": False, "False": False, "FALSE": False,
         "no": False, "No": False, "NO": False, "off": False, "Off": False, "OFF": False, "n": False, "N": False}
_NULL = ("null", "Null", "NULL", "~")
_ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/", "0": "\0", "r": "\r"}


def _dq(body):
    """Body of a double-quoted scalar with its escapes resolved."""
    out, i = "", 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            n = body[i + 1]
            if n in _ESC:
                out += _ESC[n]
                i += 2
                continue
            if n in "xuU":
                size = {"x": 2, "u": 4, "U": 8}[n]
                out += chr(int(body[i + 2:i + 2 + size], 16))
                i += 2 + size
                continue
            raise ValueError(f"unsupported escape \\{n}")
        out += c
        i += 1
    return out


def _strip_comment(s):
    """Drop a trailing ' # comment' outside quotes."""
    q = None
    for i, c in enumerate(s):
        if q:
            if c == q:
                q = None
        elif c in "'\"" and (i == 0 or s[i - 1] in " \t[,{:"):
            q = c
        elif c == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s.rstrip()


def _scalar(raw):
    s = raw.strip()
    if not s:
        return None
    if s[0] == '"' and s.endswith('"') and len(s) > 1:
        return _dq(s[1:-1])
    if s[0] == "'" and s.endswith("'") and len(s) > 1:
        return s[1:-1].replace("''", "'")
    if s[0] == "[" and s.endswith("]"):
        return [_scalar(x) for x in _split_flow(s[1:-1])]
    if s[0] == "{" and s.endswith("}"):
        out = {}
        for part in _split_flow(s[1:-1]):
            kv = _split_key(part)
            if not kv:
                raise ValueError(f"unsupported flow mapping: {s!r}")
            out[kv[0]] = _scalar(kv[1])
        return out
    if s[0] in "{[&*!" or s[0] in "'\"":
        raise ValueError(f"unsupported YAML: {s!r}")
    if s in _NULL:
        return None
    if s in _BOOL:
        return _BOOL[s]
    if _OCT.match(s):
        return int(s.replace("_", ""), 8)
    if _INT.match(s):
        return int(s.replace("_", ""))
    if _FLOAT.match(s) and s not in (".", "-.", "+."):
        return float(s.replace("_", ""))
    return s


def _split_flow(s):
    """Split the inside of [..] or {..} on commas outside quotes and brackets."""
    parts, depth, q, cur = [], 0, None, ""
    for c in s:
        if q:
            q = None if c == q else q
        elif c in "'\"":
            q = c
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
        elif c == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
            continue
        cur += c
    if q or depth:
        raise ValueError(f"unsupported flow collection: {s!r}")
    parts.append(cur.strip())
    return [p for p in parts if p]


def _split_key(s):
    """'key: value' -> (key, value); None when s is not a mapping entry."""
    if s[0] in "'\"":
        end = s.find(s[0], 1)
        if end < 0 or not s[end + 1:].startswith(":"):
            return None
        rest = s[end + 2:]
        if rest and rest[0] not in " \t":
            return None
        return s[1:end], rest.strip()
    m = re.match(r"^([^\s#][^:]*?):(?:\s+(.*)|$)", s)
    if not m:
        return None
    return m.group(1).strip(), (m.group(2) or "").strip()


def loads(text):
    lines = []
    for raw in text.split("\n"):
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            raise ValueError("tabs in indentation")
        lines.append(raw)
    pos = [0]

    def skip_blank():
        while pos[0] < len(lines):
            s = lines[pos[0]].strip()
            if s and not s.startswith("#") and s != "---":
                return
            pos[0] += 1

    def indent_of(i):
        return len(lines[i]) - len(lines[i].lstrip(" "))

    def block_scalar(style, parent_indent):
        out, ind = [], None
        while pos[0] < len(lines):
            line = lines[pos[0]]
            if line.strip():
                n = indent_of(pos[0])
                if n <= parent_indent:
                    break
                if ind is None:
                    ind = n
                out.append(line[ind:])
            else:
                out.append("")
            pos[0] += 1
        while out and not out[-1]:
            out.pop()
        if style[0] == ">":
            text_ = " ".join(x.strip() for x in out)
        else:
            text_ = "\n".join(out)
        return text_ if style.endswith("-") else text_ + "\n"

    def value_after(rest, own_indent):
        """Value of 'key:' with inline rest; nested block when rest is empty."""
        rest = _strip_comment(rest)
        if rest in (">", ">-", "|", "|-"):
            pos[0] += 1
            return block_scalar(rest, own_indent)
        pos[0] += 1
        if rest:
            return _scalar(rest)
        skip_blank()
        if pos[0] >= len(lines):
            return None
        n = indent_of(pos[0])
        s = lines[pos[0]].strip()
        if n > own_indent:
            return node(n)
        if n == own_indent and (s.startswith("- ") or s == "-"):
            return seq(n)  # "key:" followed by a sequence at the same indent
        return None

    def node(ind):
        skip_blank()
        s = lines[pos[0]].strip()
        if s.startswith("- ") or s == "-":
            return seq(ind)
        if not _split_key(_strip_comment(s)):
            pos[0] += 1  # a lone scalar on its own line, e.g. "[]" under "key:"
            return _scalar(_strip_comment(s))
        return mapping(ind)

    def mapping(ind, first=None):
        out = {}
        if first is not None:
            k, rest = first
            out[k] = value_after(rest, ind)
        while True:
            skip_blank()
            if pos[0] >= len(lines) or indent_of(pos[0]) != ind:
                if pos[0] < len(lines) and indent_of(pos[0]) > ind:
                    raise ValueError(f"bad indentation at line {pos[0] + 1}")
                return out
            s = _strip_comment(lines[pos[0]].strip())
            if s.startswith("- ") or s == "-":
                return out
            kv = _split_key(s)
            if not kv:
                raise ValueError(f"expected 'key: value' at line {pos[0] + 1}: {s!r}")
            out[kv[0]] = value_after(kv[1], ind)

    def seq(ind):
        out = []
        while True:
            skip_blank()
            if pos[0] >= len(lines) or indent_of(pos[0]) != ind:
                return out
            s = lines[pos[0]].strip()
            if not (s.startswith("- ") or s == "-"):
                return out
            body = s[1:].lstrip()
            child = ind + (len(s) - len(body))
            if not body:
                pos[0] += 1
                out.append(node(indent_of(pos[0])) if pos[0] < len(lines) else None)
                continue
            body_nc = _strip_comment(body)
            if body_nc in (">", ">-", "|", "|-"):
                pos[0] += 1
                out.append(block_scalar(body_nc, ind))
                continue
            kv = _split_key(body_nc) if body_nc[0] not in "[{" else None
            if kv:
                out.append(mapping(child, first=kv))
            else:
                pos[0] += 1
                out.append(_scalar(body_nc))

    skip_blank()
    if pos[0] >= len(lines):
        return None
    return node(indent_of(pos[0]))


def load(path):
    with open(path, encoding="utf-8") as f:
        return loads(f.read())
