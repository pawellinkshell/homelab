"""Stdlib reader for the YAML subset used in compose files, Homepage config and
service-folder files (HOM-380). CT 103 has no PyYAML, and the service facts must
be generated there.

Supported: block mappings and sequences (also "- key: value" items), plain,
single- and double-quoted scalars, flow lists [a, b] of plain scalars, folded
(>, >-) and literal (|, |-) block scalars, flow mappings {a: b}, flow
collections spread over several lines (HOM-385), anchors (&x), aliases (*x) and
merge keys (<<: *x, <<: [*x, *y]; keys written in the mapping win), comments.
Not supported: tags, multi-documents, multi-line quoted scalars, aliases inside
flow mappings ({a: *x}; flow lists resolve them). Plain scalars resolve as YAML
1.1 (PyYAML safe_load) does for the common cases: null/~, true/false/yes/no/on/off,
integers (0755 octal), floats; dates stay strings. What loads() refuses raises
ValueError with "near line N" and never the text, which may be a pasted secret (HOM-2145);
it does not notice every unsupported input.
"""
import copy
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
                try:
                    out += chr(int(body[i + 2:i + 2 + size], 16))
                except (ValueError, OverflowError):
                    raise ValueError("bad escape") from None
                i += 2 + size
                continue
            raise ValueError("unsupported escape")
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
                raise ValueError("unsupported flow mapping")
            out[kv[0]] = _scalar(kv[1])
        return out
    if s[0] in "{[&*!" or s[0] in "'\"":
        raise ValueError("unsupported YAML")
    if s in _NULL:
        return None
    if s in _BOOL:
        return _BOOL[s]
    if _OCT.match(s):
        return int(s.replace("_", ""), 8)
    if _INT.match(s):
        return int(s.replace("_", ""))
    if _FLOAT.match(s) and s.lstrip("+-._")[:1].isdigit():   # not "." or "._e+1": float() would quote it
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
        raise ValueError("unsupported flow collection")
    parts.append(cur.strip())
    return [p for p in parts if p]


def _depth(s):
    """Open [ and { minus closed ones, outside quotes."""
    depth, q = 0, None
    for c in s:
        if q:
            q = None if c == q else q
        elif c in "'\"":
            q = c
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
    return depth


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
    key = m.group(1).strip()
    if _INT.match(key):  # a plain integer key is an int, as PyYAML reads it (Homepage `0:`)
        key = int(key.replace("_", ""))
    return key, (m.group(2) or "").strip()


def loads(text):
    lines = []
    for n, raw in enumerate(text.split("\n"), 1):
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            raise ValueError(f"tabs in indentation near line {n}")
        lines.append(raw)
    pos = [0]
    anchors = {}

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

    def flow_rest(rest):
        """rest plus the following lines while a flow collection [..] or {..} is open."""
        if not rest or rest[0] not in "[{":
            return rest
        while _depth(rest) > 0:
            if pos[0] + 1 >= len(lines):
                raise ValueError("unclosed flow collection")
            pos[0] += 1
            rest += " " + _strip_comment(lines[pos[0]].strip())
        return rest

    def anchored(rest):
        """(anchor name or None, rest without the '&name' prefix)."""
        if not rest.startswith("&"):
            return None, rest
        m = re.match(r"^&([^\s\[\]{},]+)\s*(.*)$", rest)
        if not m:
            raise ValueError("bad anchor")
        return m.group(1), m.group(2)

    def inline(rest):
        """Value of an inline scalar, flow collection or alias."""
        if rest.startswith("*"):
            name = rest[1:]
            if name not in anchors:
                raise ValueError("unknown alias")
            return copy.deepcopy(anchors[name])
        if rest[0] == "[" and rest.endswith("]") and "*" in rest:
            return [inline(x) for x in _split_flow(rest[1:-1])]
        return _scalar(rest)

    def value_after(rest, own_indent):
        """Value of 'key:' with inline rest; nested block when rest is empty."""
        name, rest = anchored(_strip_comment(rest))
        value = plain_value(rest, own_indent)
        if name:
            anchors[name] = value
            return copy.deepcopy(value)
        return value

    def plain_value(rest, own_indent):
        if rest in (">", ">-", "|", "|-"):
            pos[0] += 1
            return block_scalar(rest, own_indent)
        rest = flow_rest(rest)
        pos[0] += 1
        if rest:
            return inline(rest)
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

    def entry(out, kv, ind):
        """One 'key: value' of a mapping; a merge key (<<) adds only keys the mapping
        does not have, so keys written before or after it win."""
        k, rest = kv
        if k != "<<":
            out[k] = value_after(rest, ind)
            return
        value = value_after(rest, ind)
        for part in value if isinstance(value, list) else [value]:
            if not isinstance(part, dict):
                raise ValueError("merge key needs a mapping or a list of mappings")
            for mk, mv in part.items():
                out.setdefault(mk, mv)

    def mapping(ind, first=None):
        out = {}
        if first is not None:
            entry(out, first, ind)
        while True:
            skip_blank()
            if pos[0] >= len(lines) or indent_of(pos[0]) != ind:
                if pos[0] < len(lines) and indent_of(pos[0]) > ind:
                    raise ValueError("bad indentation")
                return out
            s = _strip_comment(lines[pos[0]].strip())
            if s.startswith("- ") or s == "-":
                return out
            kv = _split_key(s)
            if not kv:
                raise ValueError("expected 'key: value'")
            entry(out, kv, ind)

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
            if not _strip_comment(body):
                pos[0] += 1
                skip_blank()
                deeper = pos[0] < len(lines) and indent_of(pos[0]) > ind
                out.append(node(indent_of(pos[0])) if deeper else None)
                continue
            name, body_nc = anchored(_strip_comment(body))
            if name and not body_nc:
                out.append(value_after("&" + name, ind))
                continue
            if body_nc in (">", ">-", "|", "|-"):
                pos[0] += 1
                item = block_scalar(body_nc, ind)
            else:
                kv = _split_key(body_nc) if body_nc[0] not in "[{*" else None
                if kv:
                    item = mapping(child, first=kv)
                else:
                    body_nc = flow_rest(body_nc)
                    pos[0] += 1
                    item = inline(body_nc)
            if name:
                anchors[name] = item
                item = copy.deepcopy(item)
            out.append(item)

    skip_blank()
    if pos[0] >= len(lines):
        return None
    try:
        return node(indent_of(pos[0]))
    except ValueError as e:
        raise ValueError(f"{e} near line {min(pos[0] + 1, len(lines))}") from None


def load(path):
    with open(path, encoding="utf-8") as f:
        return loads(f.read())
