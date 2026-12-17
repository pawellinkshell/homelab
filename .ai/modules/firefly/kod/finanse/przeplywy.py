#!/usr/bin/env python3
"""Monthly cash-flow view from Firefly III data (HOM-156).

Reads one month of transactions (read-only) and shows where the money came from and where it
went: income -> accounts -> expense categories, loan instalments, savings. Output: a Markdown
report on stdout and, with --html, one self-contained HTML file with a Sankey chart (inline SVG,
no scripts, nothing fetched from the internet).

  python3 .ai/modules/firefly/kod/finanse/przeplywy.py                 # previous month, report on stdout
  python3 .ai/modules/firefly/kod/finanse/przeplywy.py 2026-10 --html /tmp/przeplywy.html

Token: env FIREFLY_TOKEN (a read-only use; the script only sends GET requests).

How a transaction split is counted (amounts in PLN):
- revenue -> account: income, grouped by category, else by payer; only the largest stay separate,
- account -> expense: spending by category; category "Kredyty i raty" joins the instalments group,
- account -> liability: instalment (capital); liability -> account: loan payout (income side),
- account <-> savings account: put aside / taken from savings (net per pair of accounts),
- account <-> own account in another currency: currency exchange (net),
- category "Rozliczenia z partnerką" (set by the local rule in kategorie.py): money from the partner and
  to her, shown apart from income and spending,
- tag "wspólne z partnerką" on a withdrawal: also summed per category as shared spending,
- transfers between own PLN accounts: netted per pair, circular moves cancelled; never income or expense,
- opening balances and reconciliations: skipped.
Each account is balanced with "Zostaje na kontach" or "Z salda kont", so both sides add up.
The reports hold real amounts and names: never commit them.
"""
import argparse
import datetime
import html
import os
import sys
from collections import defaultdict
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kategorie import PARTNER_CATEGORY, SHARED_TAG, Firefly  # noqa: E402

PLN = "PLN"
DEBT_CATEGORY = "Kredyty i raty"
LIABILITY_TYPES = ("Loan", "Debt", "Mortgage")
TOP_INCOME = 6

# Node groups. Sources feed accounts, sinks take from them.
INCOME, FROM_PARTNER, FROM_SAVINGS, FROM_FX, FROM_BALANCE = "przychody", "od_partnerki", "z_oszczednosci", "z_walut", "z_salda"
ACCOUNT = "konto"
EXPENSE, TO_PARTNER, DEBT, SAVINGS, FX, BALANCE = "wydatki", "do_partnerki", "raty", "oszczednosci", "waluty", "saldo"
SOURCES = (INCOME, FROM_PARTNER, FROM_SAVINGS, FROM_FX, FROM_BALANCE)
SINKS = (EXPENSE, TO_PARTNER, DEBT, SAVINGS, FX, BALANCE)
# Sink group -> source group for the same real account, used for netting.
MIRROR = {SAVINGS: FROM_SAVINGS, FX: FROM_FX}
GROUP_TITLE = {
    INCOME: "Przychody", FROM_PARTNER: "Od partnerki", TO_PARTNER: "Do partnerki", FROM_SAVINGS: "Wyjęte z oszczędności", FROM_FX: "Z kont walutowych",
    FROM_BALANCE: "Z salda kont", ACCOUNT: "Konta", EXPENSE: "Wydatki", DEBT: "Raty i kredyty",
    SAVINGS: "Odłożone na oszczędności", FX: "Na konta walutowe", BALANCE: "Zostaje na kontach",
}
FX_LABEL = "Konta walutowe"
NO_CATEGORY = "Bez kategorii"
PARTNER_LABEL = "Rozliczenia z partnerką"  # node label: the report never shows her name
MONTH_FORMAT = "%Y-%m"


def month_range(month):
    """'2026-10' -> ('2026-10-01', '2026-10-31')."""
    first = datetime.datetime.strptime(month, MONTH_FORMAT).date()
    last = (first.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
    return first.isoformat(), last.isoformat()


def previous_month(today):
    return (today.replace(day=1) - datetime.timedelta(days=1)).strftime("%Y-%m")


def side(split, which, assets):
    """Node (group, label) for the source or destination of a split, or None when it is not a flow."""
    kind, name = split[which + "_type"], split[which + "_name"]
    category = split.get("category_name")
    if kind == "Asset account":
        info = assets.get(str(split[which + "_id"]), {})
        if info.get("currency", PLN) != PLN:
            return (FROM_FX if which == "source" else FX, FX_LABEL)
        if info.get("role") == "savingAsset":
            return (FROM_SAVINGS if which == "source" else SAVINGS, name)
        return (ACCOUNT, name)
    if kind in LIABILITY_TYPES:
        return (INCOME, "Wypłata kredytu: " + name) if which == "source" else (DEBT, name)
    if kind == "Revenue account":
        if category == PARTNER_CATEGORY:
            return (FROM_PARTNER, PARTNER_LABEL)
        return (INCOME, category or name)
    if kind == "Expense account":
        if category == PARTNER_CATEGORY:
            return (TO_PARTNER, PARTNER_LABEL)
        if category == DEBT_CATEGORY:
            return (DEBT, "Odsetki i opłaty kredytowe")
        return (EXPENSE, category or NO_CATEGORY)
    if kind == "Cash account":
        return (INCOME, "Gotówka") if which == "source" else (EXPENSE, category or "Gotówka")
    return None


def pln_amount(split):
    """Amount in PLN, or None when the split has no PLN leg."""
    if split["currency_code"] == PLN:
        return abs(D(split["amount"]))
    if split.get("foreign_currency_code") == PLN and split.get("foreign_amount"):
        return abs(D(split["foreign_amount"]))
    return None


def collect(splits, assets):
    """Sum splits into raw links {(source node, destination node): amount}.

    Returns (links, other, skipped): `other` holds spending and income of accounts in other
    currencies, {(currency, 'wydatki'|'przychody'): amount}, which stay outside the PLN picture;
    `skipped` counts transfers left out because they have no amount in PLN.
    """
    links, other, skipped = defaultdict(D), defaultdict(D), 0
    for split in splits:
        src, dst = side(split, "source", assets), side(split, "destination", assets)
        if src is None or dst is None:
            continue
        if (src[0], dst[0]) in ((FROM_SAVINGS, SAVINGS), (FROM_FX, FX)):
            continue  # savings -> savings, exchange between two foreign accounts: nothing leaves the group
        amount = pln_amount(split)
        if amount is None:
            if split["type"] in ("withdrawal", "deposit"):
                key = EXPENSE if split["type"] == "withdrawal" else INCOME
                other[(split["currency_code"], key)] += abs(D(split["amount"]))
            else:
                skipped += 1
            continue
        if amount:
            links[(src, dst)] += amount
    return links, other, skipped


def shared_spending(splits):
    """{category: amount in PLN} of withdrawals tagged as shared with the partner."""
    out = defaultdict(D)
    for split in splits:
        if split["type"] == "withdrawal" and SHARED_TAG in (split.get("tags") or []):
            amount = pln_amount(split)
            if amount:
                out[split.get("category_name") or NO_CATEGORY] += amount
    return dict(out)


def net(links):
    """Net opposite flows: account A <-> account B, account <-> savings, account <-> foreign accounts.

    A direct move between savings and foreign accounts (no everyday account in between) stays as it is.
    """
    out = defaultdict(D)
    for (src, dst), amount in links.items():
        if src[0] in MIRROR.values() and dst[0] == ACCOUNT:  # store as a negative flow account -> sink
            sink = next(s for s, m in MIRROR.items() if m == src[0])
            out[(dst, (sink, src[1]))] -= amount
        elif src[0] == ACCOUNT and dst[0] == ACCOUNT and (dst, src) in out:
            out[(dst, src)] -= amount
        else:
            out[(src, dst)] += amount
    result = {}
    for (src, dst), amount in out.items():
        if amount > 0:
            result[(src, dst)] = amount
        elif amount < 0 and dst[0] in MIRROR and src[0] == ACCOUNT:
            result[((MIRROR[dst[0]], dst[1]), src)] = -amount
        elif amount < 0:
            result[(dst, src)] = -amount
    return result


def find_cycle(edges):
    """Return a list of edges forming a cycle among account -> account links, or None."""
    graph = defaultdict(list)
    for src, dst in edges:
        graph[src].append(dst)
    state = {}

    def visit(node, path):
        state[node] = 1
        for nxt in graph[node]:
            if state.get(nxt) == 1:
                nodes = path[path.index(nxt):] + [nxt] if nxt in path else [node, nxt]
                return list(zip(nodes, nodes[1:]))
            if nxt not in state:
                found = visit(nxt, path + [nxt])
                if found:
                    return found
        state[node] = 2
        return None

    for start in sorted(graph):
        if start not in state:
            found = visit(start, [start])
            if found:
                return found
    return None


def cancel_cycles(links):
    """Remove circular transfers (A -> B -> C -> A): they change no balance and cannot be drawn."""
    links = dict(links)
    while True:
        cycle = find_cycle([k for k in links if k[0][0] == ACCOUNT and k[1][0] == ACCOUNT])
        if not cycle:
            return links
        low = min(links[edge] for edge in cycle)
        for edge in cycle:
            links[edge] -= low
            if not links[edge]:
                del links[edge]


def fold_income(links, top=TOP_INCOME):
    """Keep the `top` largest income sources, fold the rest into one node."""
    totals = defaultdict(D)
    for (src, _dst), amount in links.items():
        if src[0] == INCOME:
            totals[src] += amount
    keep = set(sorted(totals, key=lambda n: (-totals[n], n))[:top])
    out = defaultdict(D)
    for (src, dst), amount in links.items():
        if src[0] == INCOME and src not in keep:
            src = (INCOME, "Pozostałe przychody")
        out[(src, dst)] += amount
    return dict(out)


def balance(links):
    """Add 'stays on accounts' / 'from account balances' links so every account node adds up."""
    inflow, outflow = defaultdict(D), defaultdict(D)
    for (src, dst), amount in links.items():
        outflow[src] += amount
        inflow[dst] += amount
    out = dict(links)
    for node in sorted(set(inflow) | set(outflow)):
        if node[0] != ACCOUNT:
            continue
        diff = inflow[node] - outflow[node]
        if diff > 0:
            out[(node, (BALANCE, GROUP_TITLE[BALANCE]))] = diff
        elif diff < 0:
            out[((FROM_BALANCE, GROUP_TITLE[FROM_BALANCE]), node)] = -diff
    return out


def build(splits, assets):
    """Splits -> (balanced links, info).

    info: 'other' = other-currency totals, 'skipped' = transfers without a PLN amount,
    'shared' = spending tagged as shared with the partner, by category.
    """
    links, other, skipped = collect(splits, assets)
    info = {"other": dict(other), "skipped": skipped, "shared": shared_spending(splits)}
    return balance(fold_income(cancel_cycles(net(links)))), info


def group_totals(links):
    """{group: {label: amount}} for source and sink groups; transfers between accounts excluded."""
    totals = defaultdict(lambda: defaultdict(D))
    for (src, dst), amount in links.items():
        if src[0] != ACCOUNT:
            totals[src[0]][src[1]] += amount
        if dst[0] != ACCOUNT:
            totals[dst[0]][dst[1]] += amount
    return totals


def money(amount, grosze=True):
    text = f"{amount:,.2f}" if grosze else f"{amount:,.0f}"
    return text.replace(",", " ").replace(".", ",") + " zł"


def md_table(title, rows, total_label="Razem"):
    total = sum(rows.values(), D(0))
    lines = [f"## {title}", "", "| Pozycja | Kwota | Udział |", "|---|---:|---:|"]
    for label, amount in sorted(rows.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"| {label} | {money(amount)} | {amount * 100 / total:.0f}% |")
    lines += [f"| **{total_label}** | **{money(total)}** | |", ""]
    return lines


def partner_lines(tot, shared):
    """Plain-text facts about settlements and shared spending; [] when there is nothing to say."""
    lines = []
    if tot[FROM_PARTNER] or tot[TO_PARTNER]:
        lines.append(f"Od partnerki wpłynęło {money(tot[FROM_PARTNER])}, do partnerki wyszło {money(tot[TO_PARTNER])}, "
                     f"netto {money(tot[FROM_PARTNER] - tot[TO_PARTNER])}. "
                     "To rozliczenia, nie przychód ani wydatek.")
    if shared:
        lines.append(f"Wydatki z tagiem „{SHARED_TAG}”: {money(sum(shared.values(), D(0)))}. "
                     "Są też policzone w wydatkach powyżej. Podział tych kosztów liczy aplikacja rozliczeń (Spliit).")
    return lines


def skipped_line(skipped):
    return (f"Pominięte przelewy bez kwoty w PLN: {skipped} (z konta walutowego lub na nie, bez kwoty przeliczenia na PLN)."
            if skipped else "")


def report(month, links, info):
    """Markdown report."""
    other, shared = info.get("other", {}), info.get("shared", {})
    totals = group_totals(links)
    tot = {g: sum(totals[g].values(), D(0)) for g in SOURCES + SINKS}
    left, right = sum(tot[g] for g in SOURCES), sum(tot[g] for g in SINKS)
    lines = [f"# Przepływy pieniędzy: {month}", "", "Kwoty w PLN. Przelewy między własnymi kontami nie są przychodem ani wydatkiem.", "",
             "| Skąd | Kwota | Dokąd | Kwota |", "|---|---:|---|---:|"]
    for src, dst in zip(SOURCES + ("",), SINKS):
        cell = f"| {GROUP_TITLE[src]} | {money(tot[src])} " if src else "| | "
        lines.append(cell + f"| {GROUP_TITLE[dst]} | {money(tot[dst])} |")
    lines += [f"| **Razem** | **{money(left)}** | **Razem** | **{money(right)}** |", ""]
    change = tot[BALANCE] - tot[FROM_BALANCE]
    lines += [f"Zmiana salda kont w PLN w tym miesiącu: {money(change)} "
              f"(przychody {money(tot[INCOME])} + rozliczenia z partnerką netto {money(tot[FROM_PARTNER] - tot[TO_PARTNER])} "
              f"− wydatki {money(tot[EXPENSE])} − raty {money(tot[DEBT])} "
              f"− oszczędności netto {money(tot[SAVINGS] - tot[FROM_SAVINGS])} "
              f"− waluty netto {money(tot[FX] - tot[FROM_FX])}).", ""]
    for group in (INCOME, EXPENSE, DEBT, SAVINGS, FROM_SAVINGS):
        if totals[group]:
            lines += md_table(GROUP_TITLE[group], totals[group])
    facts = partner_lines(tot, shared)
    if facts:
        lines += ["## Rozliczenia z partnerką i wspólne wydatki", ""] + [x for fact in facts for x in (fact, "")]
    if shared:
        lines += md_table("Wspólne wydatki według kategorii", shared)
    accounts = defaultdict(lambda: defaultdict(D))
    for (src, dst), amount in links.items():
        if src[0] == ACCOUNT:
            column = {ACCOUNT: "przelew_wy", BALANCE: "zmiana"}.get(dst[0], "wydane")
            accounts[src[1]][column] += amount
        if dst[0] == ACCOUNT:
            column = {ACCOUNT: "przelew_we", FROM_BALANCE: "zmiana"}.get(src[0], "wplynelo")
            accounts[dst[1]][column] += -amount if column == "zmiana" else amount
    if accounts:
        lines += ["## Konta", "", "| Konto | Wpłynęło | Wyszło | Przelewy własne (netto) | Zmiana salda |", "|---|---:|---:|---:|---:|"]
        for name in sorted(accounts):
            row = accounts[name]
            lines.append(f"| {name} | {money(row['wplynelo'])} | {money(row['wydane'])} "
                         f"| {money(row['przelew_we'] - row['przelew_wy'])} | {money(row['zmiana'])} |")
        lines += ["", "„Wpłynęło” i „Wyszło” to ruch z zewnątrz i na zewnątrz (z oszczędnościami i walutami). "
                  "Przelewy własne są policzone netto, po odjęciu przelewów w kółko.", ""]
    if other:
        lines += ["## Konta w innych walutach", "", "Poza obrazem w PLN:", ""]
        for (currency, kind), amount in sorted(other.items()):
            text = f"{amount:,.2f}".replace(",", " ").replace(".", ",")
            lines.append(f"- {GROUP_TITLE[kind].lower()} {text} {currency}")
        lines.append("")
    if info.get("skipped"):
        lines += [skipped_line(info["skipped"]), ""]
    return "\n".join(lines)


# ---- Sankey chart (inline SVG) ----

ACCOUNT_OUT = "konto_wy"  # chart only: the account the money was paid from
GROUP_ORDER = {g: i for i, g in enumerate((INCOME, FROM_PARTNER, FROM_SAVINGS, FROM_FX, FROM_BALANCE, ACCOUNT, ACCOUNT_OUT,
                                           EXPENSE, TO_PARTNER, DEBT, SAVINGS, FX, BALANCE))}
# CSS variable per group: colour follows the kind of money, labels carry the names.
GROUP_COLOR = {INCOME: "income", FROM_PARTNER: "partner", TO_PARTNER: "partner", FROM_SAVINGS: "savings", FROM_FX: "neutral", FROM_BALANCE: "neutral",
               ACCOUNT: "account", ACCOUNT_OUT: "account",
               EXPENSE: "expense", DEBT: "debt", SAVINGS: "savings", FX: "neutral", BALANCE: "neutral"}
SINK_LABEL_CHARS = 38
COLUMNS, NODE_W, COL_GAP, PAD, MIN_SLOT, PLOT_H, LABEL_W, HEAD_H, LABEL_CHARS = 4, 14, 230, 12, 18, 560, 250, 24, 26

STYLE = """
.viz-root{color-scheme:light;--surface:#fcfcfb;--text:#0b0b0b;--text2:#52514e;--grid:#e3e2de;
--account:#2a78d6;--expense:#eb6834;--income:#1baf7a;--savings:#eda100;--debt:#e87ba4;--partner:#8a63d2;--neutral:#8a8983;
background:var(--surface);color:var(--text);font:14px/1.45 system-ui,sans-serif;margin:0;padding:24px}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--surface:#1a1a19;--text:#f0efec;--text2:#c3c2b7;--grid:#3a3936;
--account:#3987e5;--expense:#d95926;--income:#199e70;--savings:#c98500;--debt:#d55181;--partner:#9b7be0;--neutral:#8f8e88}}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:28px 0 8px}p{color:var(--text2);margin:0 0 12px;max-width:70ch}
svg{display:block;max-width:100%;height:auto}svg text{fill:var(--text);font-size:12px}svg text.v{fill:var(--text2)}
.link{fill-opacity:.28}.link:hover{fill-opacity:.6}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;color:var(--text2);margin:0 0 12px;padding:0;list-style:none}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}
.scroll{overflow-x:auto}table{border-collapse:collapse;margin:0 0 8px}th,td{padding:4px 12px 4px 0;text-align:left;
border-bottom:1px solid var(--grid)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}th{color:var(--text2);font-weight:500}
"""


def chart_links(links):
    """Links for the chart: sources -> account the money arrived on -> account it was paid from -> sinks.

    Transfers between own accounts become links between the two account columns. Money passed on
    through a chain of accounts is traced back to the account it arrived on, in proportion.
    """
    supply, demand, moves = defaultdict(D), defaultdict(D), defaultdict(dict)
    out = {}
    for (src, dst), amount in links.items():
        if src[0] == ACCOUNT and dst[0] == ACCOUNT:
            moves[src[1]][dst[1]] = amount
        elif dst[0] == ACCOUNT:
            supply[dst[1]] += amount
            out[(src, dst)] = amount
        elif src[0] == ACCOUNT:
            demand[src[1]] += amount
            out[((ACCOUNT_OUT, src[1]), dst)] = amount
        else:
            out[(src, dst)] = amount
    names = set(supply) | set(demand) | set(moves) | {b for a in moves for b in moves[a]}
    origin = {name: defaultdict(D, {name: supply[name]} if supply[name] else {}) for name in names}
    waiting = {name: sum(1 for a in moves if name in moves[a]) for name in names}
    ready = sorted(name for name in names if not waiting[name])
    while ready:  # topological order: account links are acyclic after cancel_cycles
        name = ready.pop(0)
        total = sum(origin[name].values(), D(0))
        if not total:
            continue
        for first, amount in origin[name].items():
            if demand[name]:
                out[((ACCOUNT, first), (ACCOUNT_OUT, name))] = amount * demand[name] / total
            for target, moved in moves[name].items():
                origin[target][first] += amount * moved / total
        for target in moves[name]:
            waiting[target] -= 1
            if not waiting[target]:
                ready.append(target)
    return {k: v for k, v in out.items() if v > 0}


def column_of(node):
    if node[0] in SOURCES:
        return 0
    return {ACCOUNT: 1, ACCOUNT_OUT: 2}.get(node[0], 3)


def layout(links):
    """Place nodes in four columns. Returns ({node: (column, y, height, value)}, scale, height)."""
    inflow, outflow = defaultdict(D), defaultdict(D)
    for (src, dst), amount in links.items():
        outflow[src] += amount
        inflow[dst] += amount
    value = {n: max(inflow[n], outflow[n]) for n in set(inflow) | set(outflow)}
    by_col = defaultdict(list)
    for node in value:
        by_col[column_of(node)].append(node)
    biggest = max(sum(value[n] for n in col) for col in by_col.values())
    scale = D(PLOT_H) / biggest if biggest else D(1)
    placed, height = {}, 0
    for col, members in by_col.items():
        members.sort(key=lambda n: (GROUP_ORDER[n[0]], -value[n], n[1]))
        y = float(HEAD_H)
        for node in members:
            h = max(float(value[node] * scale), 1.0)
            placed[node] = (col, y, h, value[node])
            y += max(h, MIN_SLOT) + PAD
        height = max(height, y)
    return placed, scale, height


def svg(links):
    links = chart_links(links)
    placed, scale, height = layout(links)
    width = LABEL_W * 2 + COLUMNS * NODE_W + (COLUMNS - 1) * COL_GAP

    def x_of(col):
        return LABEL_W + col * (NODE_W + COL_GAP)

    out_y = {n: p[1] for n, p in placed.items()}
    in_y = dict(out_y)
    parts = [f'<svg viewBox="0 0 {width} {height + 8:.0f}" width="{width}" role="img" '
             f'aria-label="Wykres przepływów: skąd przyszły pieniądze i dokąd poszły">']
    for col, head in enumerate(("Skąd", "Wpłynęło na konto", "Zapłacono z konta", "Na co")):
        x, anchor = (x_of(col) + NODE_W, "end") if col in (0, 1) else (x_of(col), "start")
        parts.append(f'<text class="v" x="{x}" y="12" text-anchor="{anchor}">{head}</text>')
    order = sorted(links, key=lambda k: (placed[k[0]][0], placed[k[0]][1], placed[k[1]][0], placed[k[1]][1]))
    for src, dst in order:
        amount = links[(src, dst)]
        h = max(float(amount * scale), 0.6)
        x0, x1 = x_of(placed[src][0]) + NODE_W, x_of(placed[dst][0])
        y0, y1 = out_y[src], in_y[dst]
        out_y[src] += float(amount * scale)
        in_y[dst] += float(amount * scale)
        mid = (x0 + x1) / 2
        path = (f"M{x0},{y0:.1f} C{mid},{y0:.1f} {mid},{y1:.1f} {x1},{y1:.1f} L{x1},{y1 + h:.1f} "
                f"C{mid},{y1 + h:.1f} {mid},{y0 + h:.1f} {x0},{y0 + h:.1f} Z")
        color = GROUP_COLOR[src[0] if src[0] in SOURCES else dst[0]]
        title = html.escape(f"{src[1]} → {dst[1]}: {money(amount)}")
        parts.append(f'<path class="link" d="{path}" fill="var(--{color})"><title>{title}</title></path>')
    for node, (col, y, h, value) in sorted(placed.items(), key=lambda kv: (kv[1][0], kv[1][1])):
        x = x_of(col)
        title = html.escape(f"{node[1]}: {money(value)}")
        parts.append(f'<rect x="{x}" y="{y:.1f}" width="{NODE_W}" height="{h:.1f}" rx="2" '
                     f'fill="var(--{GROUP_COLOR[node[0]]})"><title>{title}</title></rect>')
        tx, anchor = (x - 6, "end") if col in (0, 1) else (x + NODE_W + 6, "start")
        limit = LABEL_CHARS if col < COLUMNS - 1 else SINK_LABEL_CHARS  # the last column has the whole margin
        label = node[1] if len(node[1]) <= limit else node[1][:limit - 1] + "…"
        parts.append(f'<text x="{tx}" y="{y + min(h, MIN_SLOT) / 2 + 4:.1f}" text-anchor="{anchor}">'
                     f'{html.escape(label)} <tspan class="v">{html.escape(money(value, grosze=False))}</tspan></text>')
    parts.append("</svg>")
    return "\n".join(parts)


def html_table(title, rows):
    total = sum(rows.values(), D(0))
    out = [f"<h2>{html.escape(title)}</h2>", '<div class="scroll"><table>',
           '<tr><th>Pozycja</th><th class="n">Kwota</th><th class="n">Udział</th></tr>']
    for label, amount in sorted(rows.items(), key=lambda kv: (-kv[1], kv[0])):
        out.append(f'<tr><td>{html.escape(label)}</td><td class="n">{html.escape(money(amount))}</td>'
                   f'<td class="n">{amount * 100 / total:.0f}%</td></tr>')
    out.append(f'<tr><th>Razem</th><th class="n">{html.escape(money(total))}</th><th></th></tr></table></div>')
    return out


def page(month, links, info):
    """Self-contained HTML page: Sankey chart plus the same numbers as tables."""
    other, shared = info.get("other", {}), info.get("shared", {})
    totals = group_totals(links)
    tot = {g: sum(totals[g].values(), D(0)) for g in SOURCES + SINKS}
    legend = [("income", "przychody"), ("account", "konta"), ("expense", "wydatki"), ("debt", "raty i kredyty"),
              ("savings", "oszczędności"), ("neutral", "saldo kont i waluty")]
    if tot[FROM_PARTNER] or tot[TO_PARTNER]:
        legend.insert(1, ("partner", "rozliczenia z partnerką"))
    body = [f"<h1>Przepływy pieniędzy: {html.escape(month)}</h1>",
            "<p>Od lewej: skąd przyszły pieniądze, przez które konta przeszły i na co poszły. Kwoty w PLN. "
            "Przelewy między własnymi kontami nie są przychodem ani wydatkiem. Najedź na wstęgę, żeby zobaczyć kwotę.</p>",
            '<ul class="legend">' + "".join(f'<li><i style="background:var(--{c})"></i>{html.escape(t)}</li>'
                                           for c, t in legend) + "</ul>",
            '<div class="scroll">', svg(links), "</div>"]
    for group in (INCOME, EXPENSE, DEBT, SAVINGS, FROM_SAVINGS, FX, FROM_FX, BALANCE, FROM_BALANCE):
        if totals[group]:
            body += html_table(GROUP_TITLE[group], totals[group])
    facts = partner_lines(tot, shared)
    if facts:
        body.append("<h2>Rozliczenia z partnerką i wspólne wydatki</h2>" + "".join(f"<p>{html.escape(f)}</p>" for f in facts))
    if shared:
        body += html_table("Wspólne wydatki według kategorii", shared)
    if info.get("skipped"):
        body.append(f"<p>{html.escape(skipped_line(info['skipped']))}</p>")
    if other:
        body.append("<h2>Konta w innych walutach</h2><p>" + "; ".join(
            html.escape(f"{GROUP_TITLE[kind].lower()} {amount:.2f} {currency}")
            for (currency, kind), amount in sorted(other.items())) + "</p>")
    return ('<!doctype html>\n<html lang="pl"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Przepływy {html.escape(month)}</title><style>{STYLE}</style></head>\n"
            '<body class="viz-root">\n' + "\n".join(body) + "\n</body></html>\n")


def fetch(ff, start, end):
    assets = {a["id"]: {"role": a["attributes"].get("account_role"), "currency": a["attributes"]["currency_code"]}
              for a in ff.pages("/accounts", type="asset")}
    splits = [s for group in ff.pages("/transactions", start=start, end=end) for s in group["attributes"]["transactions"]]
    return splits, assets


def write_private(path, text):
    """Write `text` to a file readable by the owner only, from the first byte (real amounts and names)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        os.fchmod(fh.fileno(), 0o600)  # an existing file keeps its old mode otherwise
        fh.write(text)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("month", nargs="?", help="YYYY-MM (default: previous month)")
    ap.add_argument("--html", metavar="FILE", help="also write the Sankey page to FILE (outside the repo)")
    args = ap.parse_args(argv)
    month = args.month or previous_month(datetime.date.today())
    try:
        start, end = month_range(month)
    except ValueError:
        sys.exit(f"Zły miesiąc: „{month}”. Podaj go jako RRRR-MM, na przykład 2026-10.")
    token = os.environ.get("FIREFLY_TOKEN")
    if not token:
        sys.exit("Brak tokenu: ustaw zmienną FIREFLY_TOKEN (osobisty token dostępu z Firefly III).")
    splits, assets = fetch(Firefly(token), start, end)
    links, info = build(splits, assets)
    if not links:
        sys.exit(f"Brak transakcji w PLN w miesiącu {month}.")
    print(report(month, links, info))
    if args.html:
        write_private(args.html, page(month, links, info))


if __name__ == "__main__":
    main()
