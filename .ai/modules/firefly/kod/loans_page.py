"""Data of the page „Kredyty i pożyczki” at /homelab/loans/ (HOM-1993), behind the Firefly login.

`dokumenty.py` calls `write()` after `kredyty.py`. It joins two files and writes the page data:
- kredyty.json: what Firefly and Paperless know (debt, instalments, documents),
- loans/terms.json: contract terms the owner typed in by hand. This file lives ONLY on the host
  (mode 600) and never goes to the repo: {"<Firefly account id>": {"nazwa": "...",
  "zrodlo": [Paperless ids], "pozycje": [["label", "value", "optional link"], ...]}}.
Only loans/page/ is mounted in `nakladka`, so terms.json itself is not reachable over HTTP.

`owner_check()` lets only the owner's Firefly account open the page (owner 24.12): `paragony`
serves it at /loans-auth for the overlay's auth_request.
"""

import hmac
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

STATE_DIR = os.environ.get("FIREFLY_STAN", "/stan")
STATUS = {"oplacona": ("paid", "✅ opłacona"), "nastepna": ("next", "⏳ następna"),
          "zalegla": ("late", "❌ zaległa"), "planowana": ("planned", "· planowana")}
LONG_NUMBER = re.compile(r"\d[\d ]{6,}\d")
FIREFLY = os.environ.get("LOANS_FIREFLY_URL", "http://app:8080")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def owner_check(cookie, allowed, opener=urllib.request.build_opener(NoRedirect).open):
    """HTTP status for the overlay: 204 = the session is the allowed account, 401 = no valid session,
    403 = another account or no allowed account set. Asks Firefly who the session is: the web
    session's API cookie (laravel_token) is valid only with the XSRF-TOKEN cookie sent back as
    X-XSRF-TOKEN. Only the cookie goes on, never an Authorization header (a token is no login)."""
    allowed = (allowed or "").strip().casefold()
    if not allowed:
        return 403
    jar = {}
    for part in (cookie or "").split(";"):
        name, _, value = part.strip().partition("=")
        jar[name] = value
    if not jar.get("laravel_token") or not jar.get("XSRF-TOKEN"):
        return 401
    req = urllib.request.Request(f"{FIREFLY}/api/v1/about/user", headers={
        "Accept": "application/json", "Cookie": cookie,
        "X-XSRF-TOKEN": urllib.parse.unquote(jar["XSRF-TOKEN"])})
    try:
        with opener(req, timeout=10) as resp:
            email = json.loads(resp.read(65536))["data"]["attributes"]["email"]
    except urllib.error.HTTPError as e:
        return 401 if e.code in (301, 302, 303, 401, 419) else 403
    except (OSError, ValueError, KeyError, TypeError):
        return 403
    if not isinstance(email, str):
        return 403
    return 204 if hmac.compare_digest(email.strip().casefold().encode(), allowed.encode()) else 403


def mask_numbers(text):
    """Every run of 8+ digits (spaces allowed) in free text becomes „…1234” (HOM-565)."""
    def mask(match):
        digits = match.group(0).replace(" ", "")
        return "…" + digits[-4:] if len(digits) >= 8 else match.group(0)
    return LONG_NUMBER.sub(mask, str(text))


def money(value):
    """1234.5 -> „1 234,50 zł” with non-breaking spaces."""
    try:
        whole, rest = divmod(abs(round(float(value) * 100)), 100)
    except (TypeError, ValueError):
        return "—"
    sign = "−" if float(value) < 0 else ""
    return sign + f"{whole:,}".replace(",", "\u00a0") + f",{rest:02d}\u00a0zł"


def day(iso):
    text = str(iso or "")[:10]
    return f"{text[8:]}.{text[5:7]}.{text[:4]}" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else "—"


def web(url):
    return str(url) if re.match(r"https?://", str(url or "")) else ""


def plural(n, one, few, many):
    if n == 1:
        return one
    return few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many


def dicts(items):
    return [x for x in items or [] if isinstance(x, dict)]


def plan_rows(loan):
    out = []
    for x in dicts(loan.get("harmonogram")):
        status, label = STATUS.get(x.get("status"), ("", "?"))
        split = ""
        if x.get("kapital") is not None:
            split = f"kapitał {money(x['kapital'])} · odsetki {money(x.get('odsetki'))}"
        out.append({"nr": x.get("nr"), "date": day(x.get("termin")), "amount": money(x.get("kwota")),
                    "status": status, "label": label, "split": split,
                    "links": [u for u in map(web, x.get("tx") or []) if u][:4]})
    return out


def fact_rows(loan, terms):
    out = []
    if loan.get("kwota"):
        out.append(["Kwota w Firefly", f"{money(loan['kwota'])} (saldo początkowe {day(loan.get('kwota_od'))})",
                    web(loan.get("link"))])
    if loan.get("oprocentowanie") is not None:
        out.append(["Oprocentowanie w Firefly", f"{str(loan['oprocentowanie']).replace('.', ',')}% rocznie", ""])
    if loan.get("z_konta"):
        out.append(["Płacone z", str(loan["z_konta"]), ""])
    if web(loan.get("subskrypcja")):
        out.append(["Subskrypcja", "terminy i reguła w Firefly", web(loan["subskrypcja"])])
    for item in terms.get("pozycje") or []:
        out.append([str(item[0]), str(item[1]), web(item[2]) if len(item) > 2 else ""])
    if not terms and loan.get("notatka"):
        out.append(["Notatka w Firefly", mask_numbers(loan["notatka"]), ""])
    return [{"label": a, "value": b, "link": c} for a, b, c in out]


def statement(loan):
    s = loan.get("wyciag")
    if not isinstance(s, dict) or not web(s.get("link")):
        return None
    balance = ""
    if s.get("saldo") is not None:
        balance = f"bank: {money(s['saldo'])} do spłaty" + (f" na {day(s['saldo_na'])}" if s.get("saldo_na") else "")
    return {"title": mask_numbers(s.get("tytul") or "dokument"), "date": day(s.get("data")),
            "link": web(s["link"]), "balance": balance}


def loan_card(loan, terms):
    plan, count = plan_rows(loan), loan.get("raty")
    rate, low = loan.get("rata"), loan.get("rata_od")
    rate_text = "—"
    if rate:
        rate_text = f"{money(low)}–{money(rate)}" if low and abs(rate - low) >= 1 else money(rate)
    if count:
        left = f"{count} {plural(count, 'rata', 'raty', 'rat')}"
        left += f" · ostatnia {loan['koniec']}" if loan.get("koniec") else ""
    else:
        left = "bez daty końca w Firefly" if rate else "brak subskrypcji w Firefly"
    paid = sum(1 for x in plan if x["status"] == "paid")
    late = sum(1 for x in plan if x["status"] == "late")
    due = next((x for x in plan if x["status"] in ("late", "next")), None)
    due_text = f"{due['amount']} · {due['date']}" if due else "—"
    if late:
        due_text = f"❌ {late} {plural(late, 'zaległa', 'zaległe', 'zaległych')} · {due_text}"
    total, debt, paid_text = loan.get("kwota"), loan.get("zostalo"), "—"
    if total and debt is not None:
        done = max(0.0, float(total) - float(debt))
        paid_text = f"{money(done)} z {money(total)} ({round(100 * done / float(total))}%)"
    if count and plan:
        paid_text += f" · {paid} z {len(plan)} rat"
    docs = [{"title": str(x.get("tytul") or f"dokument {x.get('id')}"), "link": web(x.get("link"))}
            for x in dicts(loan.get("umowa")) if web(x.get("link"))]
    return {"id": str(loan.get("id") or ""), "bank": str(loan.get("bank_nazwa") or ""),
            "name": str(loan.get("nazwa") or "?"), "number": str(loan.get("numer") or ""),
            "link": web(loan.get("link")), "debt": money(debt), "left": left, "rate": rate_text,
            "due": due_text, "late": late, "paid": paid_text, "documents": docs,
            "statement": statement(loan), "facts": fact_rows(loan, terms), "plan": plan}


def page(state, terms):
    """`terms` None = the host file is missing or broken; the page says so, nothing is hidden."""
    loans = dicts(state.get("kredyty"))
    known = terms if isinstance(terms, dict) else {}
    warnings = []
    if state.get("blad"):
        warnings.append(f"Ostatni odczyt nieudany: {str(state['blad'])[:120]}")
    if terms is None:
        warnings.append("Brak pliku z warunkami umów na hoście albo nie da się go odczytać")
    without = [str(x.get("nazwa") or "?") for x in loans if str(x.get("id")) not in known]
    if terms is not None and without:
        warnings.append("Bez spisanych warunków umowy: " + ", ".join(without))
    return {"schema": 1, "ts": state.get("ts") or 0, "warnings": warnings,
            "total": money(sum(float(x.get("zostalo") or 0) for x in loans)),
            "monthly": money(sum(float(x.get("rata") or 0) for x in loans)),
            "loans": [loan_card(x, known.get(str(x.get("id"))) or {}) for x in loans]}


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write(log):
    """Never raises: a bad file leaves the old page data, and the page shows its age."""
    try:
        base = os.path.join(STATE_DIR, "loans")
        data = page(load(os.path.join(STATE_DIR, "kredyty.json")) or {}, load(os.path.join(base, "terms.json")))
        path = os.path.join(base, "page", "data.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.chmod(path + ".tmp", 0o644)
        os.replace(path + ".tmp", path)
    except Exception as e:  # noqa: BLE001 - the document loop must outlive bad loan data
        log(f"loans page: {type(e).__name__}")
