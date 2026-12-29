"""Statement for the partner (HOM-2099): one HTML file with every entry of the Spliit group and a hash
chain over what it shows. Pure functions, stdlib only; paragony.py reads Spliit and builds the texts.

shares() is getExpenseShares of Spliit 1.30 (src/lib/shares.ts), so the balance matches to the grosz.
Chain: hash 0 = SHA-256 of the header texts, hash n = SHA-256 of hash n-1 and the cell texts of row n.
The hashes cover the visible texts, so the script in the file checks what the reader sees. Someone who
recomputes the whole chain is caught only by comparing the last hash with the one kept by the page.
"""
import hashlib
import html
import json
from html.parser import HTMLParser


def shares(e):
    """{participant id: grosze} of an entry of groups.expenses.list: floors, then the units left over go
    by the largest remainder; ties start at a position picked by the FNV-1a hash of the entry id."""
    people = sorted((p["participant"]["id"], 1 if e["splitMode"] == "EVENLY" else p["shares"]) for p in e["paidFor"])
    total, n = sum(w for _, w in people), len(people)
    if not total:
        return {pid: 0 for pid, _ in people}
    seed = 0x811C9DC5
    for char in e["id"]:                        # ids are ASCII, so a character is one UTF-16 unit
        seed = (seed ^ ord(char)) * 0x01000193 & 0xFFFFFFFF
    parts = [divmod(e["amount"] * w, total) for _, w in people]
    amounts = [floor for floor, _ in parts]
    order = sorted(range(n), key=lambda i: (-parts[i][1], (i - seed % n) % n))
    for i in order[:e["amount"] - sum(amounts)]:
        amounts[i] += 1
    return {pid: amount for (pid, _), amount in zip(people, amounts)}


def balances(expenses):
    """{participant id: paid minus own share}; plus = the others owe this person."""
    result = {}
    for e in expenses:
        payer = e["paidBy"]["id"]
        result[payer] = result.get(payer, 0) + e["amount"]
        for pid, share in shares(e).items():
            result[pid] = result.get(pid, 0) - share
    return result


def clean(text):
    """One line without control characters: the same text in Python and in the browser."""
    return "".join(c for c in " ".join(str(text).split()) if c.isprintable())


def chain(head, rows):
    """[hash of the header, hash of row 1, ...]. JSON keeps the cell borders; JSON.stringify gives the same text."""
    def link(previous, cells):
        text = previous + json.dumps(list(cells), ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()
    hashes = [link("", head)]
    for row in rows:
        hashes.append(link(hashes[-1], row))
    return hashes


STYLE = """
:root{color-scheme:light dark}
body{font:15px/1.4 system-ui,sans-serif;margin:0 auto;max-width:1100px;padding:12px}
h1{font-size:1.3em}ul{padding-left:1.2em}li,code{overflow-wrap:anywhere}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{padding:6px;border-bottom:1px solid #8886;text-align:left;vertical-align:top}
.n{text-align:right;white-space:nowrap}.h{font:11px monospace;opacity:.7}
input,select{font:inherit;padding:6px;max-width:100%}#check{font-weight:600}
.bad{color:#c2410c}tr.bad td{background:#c2410c22}
"""

SCRIPT = """
"use strict";
(async function () {
  const rows = [...document.querySelectorAll("#rows tr")];
  const texts = (nodes) => [...nodes].map((n) => n.textContent);
  const kind = document.getElementById("kind"), find = document.getElementById("find");
  const kindOf = (tr) => tr.cells[3].textContent;
  for (const k of new Set(rows.map(kindOf))) kind.append(new Option(k, k));
  const filter = () => {
    const words = find.value.toLowerCase();
    let shown = 0;
    for (const tr of rows) {
      tr.hidden = !((!kind.value || kindOf(tr) === kind.value) && tr.textContent.toLowerCase().includes(words));
      if (!tr.hidden) shown++;
    }
    document.getElementById("shown").textContent = "Widoczne: " + shown + " z " + rows.length;
  };
  kind.addEventListener("change", filter);
  find.addEventListener("input", filter);
  document.getElementById("tools").hidden = false;
  filter();

  const check = document.getElementById("check");
  if (!window.crypto || !crypto.subtle) {
    check.textContent = "Ta przeglądarka nie umie sprawdzić skrótów w pliku.";
    return;
  }
  const link = async (previous, cells) => {
    const sum = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(previous + JSON.stringify(cells)));
    return [...new Uint8Array(sum)].map((b) => b.toString(16).padStart(2, "0")).join("");
  };
  let hash = await link("", texts(document.querySelectorAll("#head li"))), bad = "";
  if (hash !== document.getElementById("start").textContent) bad = "nagłówek";
  for (const tr of rows) {
    const cells = texts(tr.cells);
    hash = await link(hash, cells.slice(0, -1));
    if (!bad && hash !== cells[cells.length - 1]) {
      bad = "wiersz " + cells[0];
      tr.className = "bad";
    }
  }
  if (!bad && hash !== document.getElementById("final").textContent) bad = "koniec listy";
  check.className = bad ? "bad" : "";
  check.textContent = bad ? "Plik zmieniono po utworzeniu. Pierwsza niezgodność: " + bad + "."
    : "Skróty się zgadzają: wiersze są takie jak przy tworzeniu pliku.";
})();
"""


def render(title, head, columns, rows):
    """(the file, its last hash). `head`: header lines; `rows`: cell texts, the kind in the fourth column.
    Everything must have gone through clean()."""
    hashes = chain(head, rows)
    esc = html.escape

    def cell(i, text):
        return f"<td{' class=n' if i > 4 else ''}>{esc(text)}</td>"
    body = "".join("<tr>" + "".join(cell(i, c) for i, c in enumerate(row)) + f"<td class=h>{h}</td></tr>\n"
                   for row, h in zip(rows, hashes[1:]))
    names = "".join(f"<th{' class=n' if i > 4 else ''}>{esc(c)}</th>" for i, c in enumerate(columns))
    return ("<!doctype html><html lang=pl><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; style-src 'unsafe-inline';"
            " script-src 'unsafe-inline'\">"
            f"<title>{esc(title)}</title><style>{STYLE}</style></head><body><h1>{esc(title)}</h1>\n"
            f"<ul id=head>{''.join(f'<li>{esc(line)}</li>' for line in head)}</ul>\n"
            "<p id=check role=status>Skróty sprawdza skrypt w tym pliku (wymaga JavaScriptu).</p>\n"
            "<p id=tools hidden><label>Rodzaj: <select id=kind><option value=''>wszystkie</option></select></label> "
            "<label>Szukaj: <input id=find type=search></label> <span id=shown></span></p>\n"
            f"<div class=scroll><table><thead><tr>{names}<th>Skrót</th></tr></thead><tbody id=rows>\n{body}</tbody></table></div>\n"
            f"<p>Skrót nagłówka: <code id=start>{hashes[0]}</code></p>"
            f"<p>Skrót końcowy: <code id=final>{hashes[-1]}</code></p>"
            "<p>Każdy skrót obejmuje poprzedni skrót i swój wiersz. Skrót końcowy porównaj z tym,"
            " który został zapisany przy tworzeniu pliku: wtedy widać też podmianę całego pliku.</p>\n"
            f"<script>{SCRIPT}</script></body></html>\n"), hashes[-1]


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.head, self.rows, self.final, self.part, self.text = [], [], "", None, None

    def handle_starttag(self, tag, attrs):
        ident = dict(attrs).get("id")
        if ident in ("head", "rows"):
            self.part = ident
        elif tag == "tr" and self.part == "rows":
            self.rows.append([])
        if (tag, self.part) in (("li", "head"), ("td", "rows")) or ident == "final":
            self.text = ""

    def handle_data(self, data):
        if self.text is not None:
            self.text += data

    def handle_endtag(self, tag):
        if tag in ("ul", "tbody"):
            self.part = None
        if self.text is None or tag not in ("li", "td", "code"):
            return
        if tag == "li":
            self.head.append(self.text)
        elif tag == "td":
            self.rows[-1].append(self.text)
        else:
            self.final = self.text
        self.text = None


def parse(text):
    """(header lines, rows without their hash cell, last hash) as a reader sees them in the file."""
    reader = _Reader()
    reader.feed(text)
    reader.close()
    return reader.head, [row[:-1] for row in reader.rows], reader.final
